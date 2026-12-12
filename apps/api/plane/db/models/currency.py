# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models


class EstimateCurrency(models.TextChoices):
    """The currencies money amounts are counted in: project costs and members' rates."""

    IRR = "IRR", "Rial"
    USD = "USD", "US Dollar"
    EUR = "EUR", "Euro"
    CNY = "CNY", "Yuan"
    RUB = "RUB", "Ruble"
    AED = "AED", "Dirham"
