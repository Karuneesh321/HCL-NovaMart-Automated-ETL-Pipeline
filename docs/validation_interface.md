# NovaMart Validation Module

## Individual Contribution
Developer: Deekshith
Role: Data Validation, QA and Testing
Branch: feature/validation-qa

## Module
src/validation/validate.py

## Function Interface

validate_data(sources, run_id=None, config=None)

## Input

Dictionary of Pandas DataFrames:
- sales
- customers
- products
- stores

## Output

Tuple containing:
1. Valid sales DataFrame
2. Rejected sales DataFrame
3. Validation summary dictionary

Rejected records include rejection_reason and run_id.

## Pipeline Integration

from src.validation.validate import validate_data

valid, rejected, summary = validate_data(
    sources, run_id=run_id, config=config
)

validated_sources = {**sources, "sales": valid}
transformed = transform_data(validated_sources)

## Validation Rules

- Required datasets and columns
- Empty source detection
- Master key integrity
- Mandatory sales values
- Duplicate order IDs
- Customer, product and store references
- Positive whole-number quantities
- Positive unit prices
- Non-negative discounts
- Discount within gross amount
- Valid order dates
- Active product verification
- Source count reconciliation

## Error Handling

Structural failures raise ValidationError.
Invalid sales records are quarantined with reasons.
Multiple rejection reasons are retained.

## Execution

python -m src.validation.run_validation

## Generated Reports

- reports/validation/validated_sales.csv
- reports/validation/validation_summary.csv
- reports/validation/validation_summary.json
- reports/validation/validation_rule_results.csv
- data/rejected/rejected_sales.csv

## Implementation Decisions

Duplicate order IDs retain the first occurrence.
Inactive or unverified products are quarantined.
Mandatory business rules are always enforced.
The config argument is reserved for integration compatibility;
configurable validation thresholds are not yet implemented.

Database recovery, incremental loading and post-load
verification require separate integration testing.
