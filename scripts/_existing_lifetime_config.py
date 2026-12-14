# SPDX-License-Identifier: MIT
"""`existing_lifetime:` config section: closure age of existing plants without a reported date."""

from pydantic import BaseModel, Field

from scripts.lib.validation.config._base import ConfigUpdater
from scripts.lib.validation.config._schema import ConfigSchema


class ExistingLifetimeConfig(BaseModel):
    """Age at which `add_existing_baseyear` retires a plant that has no `DateOut`."""

    enable: bool = Field(
        False,
        description="Upstream gives a plant of `powerplants.csv` without `DateOut` "
        "the closure year `DateIn` + the cost lifetime of its technology (CCGT, OCGT: "
        "25 years, the technical lifetime of a new plant) and drops it once that year "
        "is past; 99.8 % of the gas units have no `DateOut`. With `enable`, the "
        "lifetimes below replace the cost lifetime for that estimate only (new plants "
        "keep the cost lifetime).",
    )
    lifetime: dict[str, float] = Field(
        default_factory=lambda: {"CCGT": 37.0, "OCGT": 37.0},
        description="Years by carrier (`CCGT`, `OCGT`, `coal`, `lignite`, `oil`, "
        "`nuclear`, `urban central solid biomass CHP`). Default: gas units 37 years, "
        "the observed global average age of retired gas-fired units (Tong et al. 2019, "
        "Nature 572, 373-377, Methods).",
    )


class ExistingLifetimeConfigUpdater(ConfigUpdater):
    name: str = ""
    docs_url: str | None = None

    def update(self) -> type[ConfigSchema]:
        return self._apply_updates(
            existing_lifetime=(
                ExistingLifetimeConfig, Field(default_factory=ExistingLifetimeConfig)
            ),
        )
