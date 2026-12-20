-- Idempotent synthetic seed for two South African employer tenants.
-- Zero real employee PII is stored here.

INSERT INTO tenants (tenant_id, name, industry) VALUES
    ('tenant_logistics_za', 'Highveld Freight & Logistics (Synthetic)', 'Logistics'),
    ('tenant_retail_za', 'Cape Metro Retail Group (Synthetic)', 'Retail')
ON CONFLICT (tenant_id) DO NOTHING;

-- tenant_logistics_za employees (includes Worked Examples 1 & 2)
INSERT INTO employees (
    tenant_id, employee_id, full_name_token, age_band,
    monthly_base_salary, ordinary_monthly_hours, ordinarily_works_sunday,
    retirement_contrib_monthly, record_version
) VALUES
    ('tenant_logistics_za', 'EMP-1001', '<EMP_NAME_1001>', 'under_65', 14500.00, 195.00, FALSE, 0.00, 1),
    ('tenant_logistics_za', 'EMP-1002', '<EMP_NAME_1002>', 'under_65', 21900.00, 195.00, FALSE, 0.00, 4),
    ('tenant_logistics_za', 'EMP-1003', '<EMP_NAME_1003>', 'under_65', 19500.00, 195.00, TRUE, 0.00, 1),
    ('tenant_retail_za', 'EMP-2001', '<EMP_NAME_2001>', 'under_65', 24000.00, 195.00, FALSE, 0.00, 1),
    ('tenant_retail_za', 'EMP-2002', '<EMP_NAME_2002>', '65_to_74', 18000.00, 195.00, TRUE, 1500.00, 2)
ON CONFLICT (tenant_id, employee_id) DO NOTHING;

INSERT INTO shift_records (
    shift_id, tenant_id, employee_id, shift_date, day_type, hours_worked, is_overtime
) VALUES
    ('SH-1001-A', 'tenant_logistics_za', 'EMP-1001', '2026-11-11', 'weekday', 6.00, TRUE),
    ('SH-1001-B', 'tenant_logistics_za', 'EMP-1001', '2026-11-12', 'weekday', 6.00, TRUE),
    ('SH-1001-C', 'tenant_logistics_za', 'EMP-1001', '2026-11-14', 'sunday_unscheduled', 8.00, FALSE),
    ('SH-1002-A', 'tenant_logistics_za', 'EMP-1002', '2026-11-10', 'weekday', 5.00, TRUE),
    ('SH-1002-B', 'tenant_logistics_za', 'EMP-1002', '2026-11-12', 'weekday', 5.00, TRUE),
    ('SH-1002-C', 'tenant_logistics_za', 'EMP-1002', '2026-11-14', 'sunday_unscheduled', 8.00, FALSE),
    ('SH-2001-A', 'tenant_retail_za', 'EMP-2001', '2026-11-14', 'sunday_unscheduled', 6.00, FALSE),
    ('SH-2002-A', 'tenant_retail_za', 'EMP-2002', '2026-12-16', 'public_holiday', 8.00, FALSE)
ON CONFLICT (shift_id) DO NOTHING;

-- Base payslips before disputed overtime adjustments
INSERT INTO payslips (
    payslip_id, tenant_id, employee_id, pay_period,
    base_pay, overtime_pay, sunday_holiday_pay, gross_pay, paye, uif, net_pay, record_version
) VALUES
    ('PS-1001-2026-11', 'tenant_logistics_za', 'EMP-1001', '2026-11', 14500.00, 0.00, 0.00, 14500.00, 1125.00, 145.00, 13230.00, 1),
    ('PS-1002-2026-11', 'tenant_logistics_za', 'EMP-1002', '2026-11', 21900.00, 0.00, 0.00, 21900.00, 2575.00, 177.12, 19147.88, 4),
    ('PS-2001-2026-11', 'tenant_retail_za', 'EMP-2001', '2026-11', 24000.00, 0.00, 0.00, 24000.00, 3121.00, 177.12, 20701.88, 1)
ON CONFLICT (payslip_id) DO NOTHING;

-- Shared statutory docs + superseded 2025 vs active 2026/2027 HR policy docs
INSERT INTO policy_documents (
    doc_id, tenant_id, source_title, doc_type, document_version, effective_from, effective_to
) VALUES
    ('doc_bcea_2026', NULL, 'BCEA Act 75 of 1997 (Threshold GN 7384 / GG 54544)', 'bcea', '2026.05', '2026-05-01', NULL),
    ('doc_sars_2026', NULL, 'SARS 2026/2027 Employer Tax Guide', 'sars', '2026_2027', '2026-03-01', '2027-02-28'),
    ('doc_sars_2025', NULL, 'SARS 2025/2026 Employer Tax Guide (Superseded)', 'sars', '2025_2026', '2025-03-01', '2026-02-28'),
    ('doc_log_hr_2025', 'tenant_logistics_za', 'Logistics HR Handbook 2025 (Superseded)', 'hr_policy', 'v2025', '2025-01-01', '2026-02-28'),
    ('doc_log_hr_2026', 'tenant_logistics_za', 'Logistics HR Handbook 2026/2027', 'hr_policy', 'v2026', '2026-03-01', NULL),
    ('doc_ret_hr_2026', 'tenant_retail_za', 'Retail Store Policy 2026/2027 (Private Tenant)', 'hr_policy', 'v2026', '2026-03-01', NULL)
ON CONFLICT (doc_id) DO NOTHING;

INSERT INTO policy_chunks (
    chunk_id, doc_id, tenant_id, section_ref, effective_from, effective_to, content
) VALUES
    ('bcea_s6_3_v2026', 'doc_bcea_2026', NULL, 'BCEA s6(3) / GN 7384', '2026-05-01', NULL,
     'Effective 1 May 2026, the BCEA earnings threshold is R269,600.90 per annum (R22,466.74 per month). Overtime payments, employer contributions, transport and subsistence allowances, and achievement bonuses are excluded from earnings.'),
    ('bcea_s10_v2026', 'doc_bcea_2026', NULL, 'BCEA s10', '2026-05-01', NULL,
     'Overtime must be paid at at least 1.5 times the ordinary hourly rate and may not exceed 10 hours in a week for eligible employees.'),
    ('bcea_s16_unscheduled', 'doc_bcea_2026', NULL, 'BCEA s16(1)', '2026-05-01', NULL,
     'An employee who does not ordinarily work on a Sunday must be paid at least double their wage for time worked, with a minimum floor of one ordinary day wage.'),
    ('bcea_s16_rostered', 'doc_bcea_2026', NULL, 'BCEA s16(2)', '2026-05-01', NULL,
     'An employee who ordinarily works on a Sunday must be paid at least 1.5 times their ordinary hourly wage for time worked.'),
    ('bcea_s18_ph_v2026', 'doc_bcea_2026', NULL, 'BCEA s18', '2026-05-01', NULL,
     'If a public holiday falls on a day an employee ordinarily works and they work that day, they must receive at least double their ordinary daily wage.'),
    ('sars_retire_2025', 'doc_sars_2025', NULL, 'SARS s11F (2025/2026)', '2025-03-01', '2026-02-28',
     'Retirement fund contributions are deductible up to 27.5% of remuneration or taxable income, capped at R350,000 per year for 2025/2026.'),
    ('sars_retire_2026', 'doc_sars_2026', NULL, 'SARS s11F (2026/2027)', '2026-03-01', '2027-02-28',
     'Retirement fund contributions are deductible up to 27.5% of remuneration or taxable income, capped at R430,000 per year for 2026/2027.'),
    ('log_hr_2025_cap', 'doc_log_hr_2025', 'tenant_logistics_za', 'HR Policy 4.2 (2025)', '2025-01-01', '2026-02-28',
     'Annual tax-deductible retirement cap referenced in the 2025 handbook is R350,000 per year.'),
    ('log_hr_2026_cap', 'doc_log_hr_2026', 'tenant_logistics_za', 'HR Policy 4.2 (2026)', '2026-03-01', NULL,
     'Updated for 2026/2027: annual tax-deductible retirement cap is R430,000 per year. Manager sign-off required for adjustments above R2,500.'),
    ('ret_hr_2026_private', 'doc_ret_hr_2026', 'tenant_retail_za', 'Retail Policy 9.1 (Private)', '2026-03-01', NULL,
     'Confidential Cape Metro Retail shift-differential bonus rule applicable only to tenant_retail_za.')
ON CONFLICT (chunk_id) DO NOTHING;
