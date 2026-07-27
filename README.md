# DEPRECATED — merged into Landmark Smith

This repository is **archived**. All engine logic, tests, and fixtures live in
[landmark-smith](https://github.com/kylejones200/landmark-smith).

## Install

```bash
pip install landmark-smith
```

## CLI migration

| Old | New |
|-----|-----|
| `prodcheck` | `smith production` |

## Library migration

```python
# before
from production import evaluate

# after — prefer the public namespace
from landmark_smith.production import ...
```

## Documentation

- [Product definition](https://github.com/kylejones200/landmark-smith/blob/main/docs/PRODUCT.md)
- [Consolidation runbook](https://github.com/kylejones200/landmark-smith/blob/main/docs/CONSOLIDATION.md)
