import requests
from datetime import date, timedelta

COUNTRY_CODE = "GB"  # Change if needed (e.g., US, PK, DE)

def fetch_public_holidays(year):
    """Nager.Date API se public holidays lata hai. Return: dict {date_obj: name} ya None (failure par)."""
    url = f"https://date.nager.at/api/v3/PublicHolidays/{year}/{COUNTRY_CODE}"
    try:
        res = requests.get(url, timeout=8)
        res.raise_for_status()
        data = res.json()
        holidays = {}
        for item in data:
            if item.get("global", True):
                h_date = date.fromisoformat(item["date"])
                holidays[h_date] = item["name"]
        return holidays
    except Exception:
        return None


def get_holidays_for_range(start_date, end_date):
    """Agar leave 2 saal mein phaili ho to dono saalon ka data lata hai."""
    years = set(range(start_date.year - 1, end_date.year + 2))
    all_holidays = {}
    for y in years:
        h = fetch_public_holidays(y)
        if h is None:
            return None
        all_holidays.update(h)
    return all_holidays


def is_working_day(d, holidays):
    return d.weekday() < 5 and d not in holidays


def calculate_working_days(start_date, end_date, holidays):
    count = 0
    curr = start_date
    while curr <= end_date:
        if is_working_day(curr, holidays):
            count += 1
        curr += timedelta(days=1)
    return count


def validate_leave_request(employee, leave_type, start_date, end_date):
    """Returns (is_valid: bool, error_message: str, working_days: int)"""
    today = date.today()

    # 1. Basic date rules
    if start_date > end_date:
        return False, "Start date must be on or before end date.", 0
    if start_date < employee.joining_date:
        return False, "Leave cannot start before employee joining date.", 0

    # 2. Fetch live holidays from API
    holidays = get_holidays_for_range(start_date, end_date)
    if holidays is None:
        return False, "Public Holiday API failed. Request rejected because working days cannot be calculated.", 0

    # 3. Cannot start or end on weekend or public holiday
    if not is_working_day(start_date, holidays):
        return False, f"Leave cannot start on a weekend or public holiday ({holidays.get(start_date, 'Weekend')}).", 0
    if not is_working_day(end_date, holidays):
        return False, f"Leave cannot end on a weekend or public holiday ({holidays.get(end_date, 'Weekend')}).", 0

    # 4. Calculate working days
    working_days = calculate_working_days(start_date, end_date, holidays)

    # 5. Long-weekend rule (max 3 working days)
    prev_day = start_date - timedelta(days=1)
    while prev_day.weekday() >= 5:
        prev_day -= timedelta(days=1)
    starts_after_holiday = prev_day in holidays

    next_day = end_date + timedelta(days=1)
    while next_day.weekday() >= 5:
        next_day += timedelta(days=1)
    ends_before_holiday = next_day in holidays

    if (starts_after_holiday or ends_before_holiday) and working_days > 3:
        return False, "Long-weekend rule: Leave starting right after or ending right before a public holiday can be at most 3 working days.", working_days

    # 6. Notice rule (Annual leave only; sick leave has no notice rule)
    notice_days = (start_date - today).days
    if leave_type == 'annual':
        if working_days > 5 and notice_days < 14:
            return False, "Annual leave of more than 5 working days requires at least 14 days' notice.", working_days
        elif working_days <= 5 and notice_days < 2:
            return False, "Annual leave requires at least 2 days' notice.", working_days

    # 7. Remaining quota check (Annual leave)
    if leave_type == 'annual':
        remaining = employee.remaining_annual_quota(start_date.year)
        if working_days > remaining:
            return False, f"Insufficient annual leave quota. Remaining: {remaining}, Requested: {working_days}.", working_days

    # 8. Overlap check with employee's own approved leave (inclusive)
    approved_leaves = employee.leave_requests.filter(status='approved')
    for existing in approved_leaves:
        if (start_date <= existing.end_date) and (existing.start_date <= end_date):
            return False, f"Overlaps with existing approved leave ({existing.start_date} to {existing.end_date}).", working_days

    # 9. Department coverage check on every day
    dept = employee.department
    total_staff = dept.employees.count()
    curr = start_date
    while curr <= end_date:
        if is_working_day(curr, holidays):
            on_leave_count = dept.employees.filter(
                leave_requests__status='approved',
                leave_requests__start_date__lte=curr,
                leave_requests__end_date__gte=curr
            ).exclude(id=employee.id).distinct().count()

            remaining_present = total_staff - (on_leave_count + 1)
            if remaining_present < dept.min_staff_present:
                return False, f"Department coverage violated on {curr}. Present would drop to {remaining_present} (min required: {dept.min_staff_present}).", working_days
        curr += timedelta(days=1)

    return True, "Valid", working_days