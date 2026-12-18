from django.db import models
from django.db.models import Sum
from datetime import date

class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    min_staff_present = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.name} (Min: {self.min_staff_present})"


class Employee(models.Model):
    name = models.CharField(max_length=100)
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='employees')
    annual_leave_quota = models.PositiveIntegerField(default=20)
    joining_date = models.DateField()

    def remaining_annual_quota(self, year=None):
        if year is None:
            year = date.today().year
        used = self.leave_requests.filter(
            leave_type='annual',
            status='approved',
            start_date__year=year
        ).aggregate(total=Sum('working_days'))['total'] or 0
        return self.annual_leave_quota - used

    def __str__(self):
        return f"{self.name} - {self.department.name}"


class LeaveRequest(models.Model):
    LEAVE_TYPES = [
        ('annual', 'Annual'),
        ('sick', 'Sick'),
        ('unpaid', 'Unpaid'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='leave_requests')
    leave_type = models.CharField(max_length=10, choices=LEAVE_TYPES)
    start_date = models.DateField()
    end_date = models.DateField()
    working_days = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')

    def __str__(self):
        return f"{self.employee.name} ({self.leave_type}: {self.start_date} to {self.end_date})"