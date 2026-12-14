# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT

"""
Config validation update record for PyPSA-EUR.

Any imports included in this file will be automatically registered as config updaters and applied to the base config schema.
See the docs for more details: https://pypsa-eur.readthedocs.io/en/latest/validation_dev/#soft_fork_ext
"""

import scripts._co2_storage_config  # noqa: F401
import scripts._distribution_grid_config  # noqa: F401
import scripts._ev_flexibility_config  # noqa: F401
import scripts._existing_batteries_config  # noqa: F401
import scripts._existing_lifetime_config  # noqa: F401
import scripts._existing_only_config  # noqa: F401
import scripts._heating_stock_config  # noqa: F401
import scripts._import_limits_config  # noqa: F401
import scripts._interconnection_limits_config  # noqa: F401
import scripts._nuclear_fleet_config  # noqa: F401
import scripts._patex_config  # noqa: F401
import scripts._renewable_limits_config  # noqa: F401
