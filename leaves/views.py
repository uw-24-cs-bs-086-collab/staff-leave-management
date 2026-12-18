from django.shortcuts import render, redirect
from django.contrib import messages
from datetime import date, timedelta
from .models import Department, Employee, LeaveRequest
from .forms import LeaveRequestForm
from .services import fetch_public_holidays, validate_leave_request

def dashboard(request):
    today = date.today()

    holidays_this = fetch_public_holidays(today.year) or {}
    holidays_next = fetch_public_holidays(today.year + 1) or {}
    all_holidays = {**holidays_this, **holidays_next}

    today_holiday = all_holidays.get(today)
    upcoming = sorted([(d, name, (d - today).days) for d, name in all_holidays.items() if d > today])[:3]

    on_leave_today = LeaveRequest.objects.filter(
        status='approved',
        start_date__lte=today,
        end_date__gte=today
    ).select_related('employee', 'employee__department')

    employees = Employee.objects.select_related('department').all()
    employee_quotas = [
        {'employee': emp, 'remaining': emp.remaining_annual_quota(today.year)}
        for emp in employees
    ]

    dept_warnings = []
    for dept in Department.objects.all():
        total = dept.employees.count()
        for i in range(7):
            check_date = today + timedelta(days=i)
            on_leave_count = dept.employees.filter(
                leave_requests__status='approved',
                leave_requests__start_date__lte=check_date,
                leave_requests__end_date__gte=check_date
            ).distinct().count()
            present = total - on_leave_count
            if present < dept.min_staff_present:
                dept_warnings.append({
                    'department': dept.name,
                    'date': check_date,
                    'present': present,
                    'min_required': dept.min_staff_present
                })

    context = {
        'today': today,
        'today_holiday': today_holiday,
        'upcoming_holidays': upcoming,
        'on_leave_today': on_leave_today,
        'employee_quotas': employee_quotas,
        'dept_warnings': dept_warnings,
    }
    return render(request, 'leaves/dashboard.html', context)


def apply_leave(request):
    if request.method == 'POST':
        form = LeaveRequestForm(request.POST)
        if form.is_valid():
            lr = form.save(commit=False)
            is_valid, msg, working_days = validate_leave_request(
                lr.employee, lr.leave_type, lr.start_date, lr.end_date
            )
            lr.working_days = working_days
            if is_valid:
                lr.status = 'approved'
                lr.save()
                messages.success(request, f"Leave request submitted! Working days: {working_days}")
                return redirect('dashboard')
            else:
                messages.error(request, msg)
    else:
        form = LeaveRequestForm()
    return render(request, 'leaves/apply_leave.html', {'form': form})