from decimal import Decimal, ROUND_DOWN


def calculate_allocations(
    salary_kobo: int,
    rules: list,
) -> dict:
    """Calculate salary allocations without performing transfers."""

    if not isinstance(salary_kobo, int) or salary_kobo <= 0:
        raise ValueError("Salary must be a positive integer in kobo.")

    ordered_rules = sorted(
        rules,
        key=lambda rule: (
            0 if rule.rule_type == "fixed" else 1,
            rule.priority,
            str(rule.id),
        ),
    )

    allocations = []
    total_allocated = 0

    for rule in ordered_rules:
        if rule.rule_type == "fixed":
            amount = rule.amount_kobo

        elif rule.rule_type == "percentage":
            amount = int(
                (
                    Decimal(salary_kobo)
                    * Decimal(rule.percentage)
                    / Decimal(100)
                ).quantize(Decimal("1"), rounding=ROUND_DOWN)
            )

        else:
            raise ValueError("Unsupported split rule type.")

        if amount <= 0:
            continue

        total_allocated += amount

        if total_allocated > salary_kobo:
            raise ValueError(
                "Split allocations exceed the confirmed salary."
            )

        allocations.append({
            "rule_id": rule.id,
            "rule_name": rule.rule_name,
            "rule_type": rule.rule_type,
            "amount_kobo": amount,
            "beneficiary_id": rule.beneficiary_id,
            "destination": (
                "beneficiary"
                if rule.beneficiary_id
                else "savings"
            ),
            "priority": rule.priority,
        })

    return {
        "salary_kobo": salary_kobo,
        "total_allocated_kobo": total_allocated,
        "remaining_kobo": salary_kobo - total_allocated,
        "allocations": allocations,
    }
