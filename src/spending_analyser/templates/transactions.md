{% autoescape false %}
{% macro table(items) %}
| Date | Description | Category | Amount |
|---|---|---|---:|
{% for t in items %}
| {{ t.date }} | {{ t.label|replace('|', '/') }} | {{ t.category }} | {{ t.amount|money(t.currency) }} |
{% endfor %}
{% endmacro %}
# Spending report - {{ summary.month|month_name }}

- **Income:** {{ summary.income|money(currency) }}
- **Expenses:** {{ summary.expenses|money(currency) }}
- **Left over:** {{ summary.net|money(currency) }} ({{ '%.1f'|format(summary.savings_rate) }}%)
- **Put aside:** {{ summary.put_aside|money(currency) }}

## Categories

| Category | Amount |
|---|---:|
{% for c in summary.expense_categories + summary.savings_categories %}
| {{ c.name }} | {{ c.amount|money(currency) }} |
{% endfor %}

## Large transactions (over {{ large_limit|money(currency, 0) }})

{{ table(large) }}
## All transactions

{{ table(summary.counted) }}
{% if summary.transfers %}
## Transfers between own accounts (not counted)

{{ table(summary.transfers) }}
{% endif %}
{% if summary.other_currencies %}
## Other currencies (not counted)

{{ table(summary.other_currencies) }}
{% endif %}
{% endautoescape %}
