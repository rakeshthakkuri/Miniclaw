"""Generate sample Excel files for test_data/."""

from openpyxl import Workbook
from datetime import date
import os

BASE = os.path.join(os.path.dirname(__file__), "..", "test_data")


def create_sales_q1():
    wb = Workbook()
    ws = wb.active
    ws.title = "Sales Q1"
    ws.append(["Date", "Product", "Quantity", "Revenue", "Region"])
    rows = [
        (date(2025, 1, 5), "Widget Pro", 15, 2250.00, "West"),
        (date(2025, 1, 8), "Gadget Mini", 30, 1500.00, "East"),
        (date(2025, 1, 12), "Widget Pro", 22, 3300.00, "West"),
        (date(2025, 1, 15), "Sensor Pack", 10, 1800.00, "North"),
        (date(2025, 1, 20), "Gadget Mini", 18, 900.00, "East"),
        (date(2025, 1, 25), "Widget Pro", 12, 1800.00, "South"),
        (date(2025, 2, 1), "Sensor Pack", 25, 4500.00, "West"),
        (date(2025, 2, 5), "Widget Pro", 20, 3000.00, "North"),
        (date(2025, 2, 10), "Gadget Mini", 35, 1750.00, "East"),
        (date(2025, 2, 14), "Widget Pro", 18, 2700.00, "West"),
        (date(2025, 2, 18), "Sensor Pack", 8, 1440.00, "South"),
        (date(2025, 2, 22), "Gadget Mini", 40, 2000.00, "North"),
        (date(2025, 2, 28), "Widget Pro", 28, 4200.00, "West"),
        (date(2025, 3, 3), "Sensor Pack", 15, 2700.00, "East"),
        (date(2025, 3, 7), "Widget Pro", 32, 4800.00, "West"),
        (date(2025, 3, 12), "Gadget Mini", 22, 1100.00, "South"),
        (date(2025, 3, 16), "Widget Pro", 25, 3750.00, "North"),
        (date(2025, 3, 20), "Sensor Pack", 12, 2160.00, "West"),
        (date(2025, 3, 25), "Widget Pro", 30, 4500.00, "East"),
        (date(2025, 3, 30), "Gadget Mini", 28, 1400.00, "West"),
    ]
    for row in rows:
        ws.append(list(row))
    wb.save(os.path.join(BASE, "sales_q1.xlsx"))


def create_inventory():
    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"
    ws.append(["Item", "SKU", "Stock Count", "Warehouse", "Reorder Level"])
    rows = [
        ("Resistors 10k", "EL-1001", 500, "Warehouse B", 100),
        ("Capacitors 100uF", "EL-1002", 1200, "Warehouse B", 200),
        ("LED Red 5mm", "EL-1003", 3000, "Warehouse A", 500),
        ("Arduino Uno", "MC-2001", 45, "Warehouse A", 20),
        ("Raspberry Pi 4", "MC-2002", 12, "Warehouse C", 10),
        ("USB-C Cable 1m", "CB-3001", 800, "Warehouse A", 150),
        ("Solder Wire 60/40", "TL-4001", 95, "Warehouse B", 30),
        ("Breadboard 830pt", "TL-4002", 200, "Warehouse A", 50),
        ("Multimeter Basic", "TL-4003", 35, "Warehouse C", 10),
        ("Wire Stripper", "TL-4004", 60, "Warehouse B", 15),
        ("Heat Shrink Kit", "TL-4005", 150, "Warehouse A", 40),
        ("Oscilloscope Probe", "TL-4006", 18, "Warehouse C", 5),
        ("Power Supply 5V", "PS-5001", 75, "Warehouse B", 20),
        ("Battery Pack 9V", "PS-5002", 300, "Warehouse A", 100),
        ("Jumper Wires M-M", "CB-3002", 450, "Warehouse B", 100),
    ]
    for row in rows:
        ws.append(list(row))
    wb.save(os.path.join(BASE, "inventory.xlsx"))


def create_employee_list():
    wb = Workbook()
    ws = wb.active
    ws.title = "Employees"
    ws.append(["Name", "Department", "Role", "Start Date", "Salary"])
    rows = [
        ("Priya Sharma", "Engineering", "Senior Developer", date(2021, 3, 15), 125000),
        ("Raj Patel", "Engineering", "Tech Lead", date(2019, 7, 1), 155000),
        ("Anita Desai", "Marketing", "Marketing Manager", date(2020, 1, 10), 110000),
        ("Vikram Singh", "Sales", "Account Executive", date(2022, 5, 20), 85000),
        ("Meera Joshi", "Engineering", "Junior Developer", date(2023, 9, 1), 75000),
        ("Arjun Reddy", "Product", "Product Manager", date(2020, 11, 15), 135000),
        ("Kavita Nair", "HR", "HR Specialist", date(2021, 6, 1), 80000),
        ("Suresh Kumar", "Sales", "Sales Director", date(2018, 2, 28), 160000),
        ("Deepa Menon", "Engineering", "DevOps Engineer", date(2022, 1, 10), 120000),
        ("Amit Gupta", "Finance", "Financial Analyst", date(2023, 3, 1), 90000),
    ]
    for row in rows:
        ws.append(list(row))
    wb.save(os.path.join(BASE, "employee_list.xlsx"))


def create_budget_2025():
    wb = Workbook()
    ws = wb.active
    ws.title = "Budget 2025"
    ws.append(["Department", "Allocated", "Spent", "Remaining", "Status"])
    rows = [
        ("Engineering", 500000, 125000, 375000, "On Track"),
        ("Marketing", 200000, 80000, 120000, "On Track"),
        ("Sales", 150000, 95000, 55000, "At Risk"),
        ("HR", 100000, 22000, 78000, "On Track"),
        ("Product", 180000, 60000, 120000, "On Track"),
        ("Finance", 80000, 18000, 62000, "Under Budget"),
        ("Operations", 250000, 190000, 60000, "Over Budget"),
        ("Executive", 120000, 45000, 75000, "On Track"),
    ]
    for row in rows:
        ws.append(list(row))
    wb.save(os.path.join(BASE, "budget_2025.xlsx"))


def create_project_tracker():
    wb = Workbook()
    ws = wb.active
    ws.title = "Projects"
    ws.append(["Project", "Owner", "Status", "Deadline", "Completion %"])
    rows = [
        ("MiniClaw MVP", "Raj Patel", "In Progress", date(2025, 4, 15), 65),
        ("API Gateway v2", "Priya Sharma", "In Progress", date(2025, 5, 1), 40),
        ("Mobile App Redesign", "Arjun Reddy", "Planning", date(2025, 6, 30), 10),
        ("Data Pipeline Migration", "Deepa Menon", "In Progress", date(2025, 3, 31), 85),
        ("Customer Portal", "Meera Joshi", "On Hold", date(2025, 7, 15), 20),
        ("Analytics Dashboard", "Amit Gupta", "In Progress", date(2025, 4, 30), 55),
        ("CI/CD Overhaul", "Deepa Menon", "Completed", date(2025, 2, 28), 100),
        ("Sales CRM Integration", "Vikram Singh", "In Progress", date(2025, 5, 15), 30),
        ("Security Audit", "Raj Patel", "Planning", date(2025, 4, 1), 5),
        ("Onboarding Automation", "Kavita Nair", "In Progress", date(2025, 3, 15), 70),
        ("Performance Optimization", "Priya Sharma", "In Progress", date(2025, 4, 15), 50),
        ("Documentation Overhaul", "Arjun Reddy", "Not Started", date(2025, 8, 1), 0),
    ]
    for row in rows:
        ws.append(list(row))
    wb.save(os.path.join(BASE, "project_tracker.xlsx"))


if __name__ == "__main__":
    os.makedirs(BASE, exist_ok=True)
    create_sales_q1()
    create_inventory()
    create_employee_list()
    create_budget_2025()
    create_project_tracker()
    print(f"Created 5 Excel files in {BASE}/")
