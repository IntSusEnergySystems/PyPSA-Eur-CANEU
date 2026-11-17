# SPDX-License-Identifier: MIT
"""NUTS population parsing of build_biomass_potentials (fork fix: Eurostat added a
leading 'freq' column, which shifted the region code column)."""

import gzip
import types

import pytest

import scripts.build_biomass_potentials as b

OLD = "unit,geo\\time\t2012 \t2013 \nTHS,DE\t80000 \t80500 \nTHS,DE11\t4000 \t4100 \n"
NEW = ("freq,unit,geo\\TIME_PERIOD\t2012 \t2013 \nA,THS,DE\t80000 \t80500 \n"
       "A,THS,DE11\t4000 \t4100 p\n")


@pytest.mark.parametrize("text", [OLD, NEW])
def test_region_index(tmp_path, text):
    fn = tmp_path / "pop.tsv.gz"
    with gzip.open(fn, "wt") as f:
        f.write(text)
    b.snakemake = types.SimpleNamespace(
        input=types.SimpleNamespace(nuts3_population=str(fn), swiss_cantons=None,
                                    swiss_population=None)
    )
    pop = b.build_nuts_population_data(2013)
    assert pop.at["DE11", "total"] == 4100
    assert pop.at["DE11", "ct"] == "DE"


def test_nuts0_total_kept_when_codes_changed(monkeypatch):
    """Population has only one of FR's two NUTS 2013 regions (the other's code
    changed): the national value is kept, the rest goes to the unmatched region."""
    import pandas as pd

    pop = pd.DataFrame({"total": [60.0, 40.0], "ct": ["FR", "FR"]}, index=["FR10", "FRY1"])
    monkeypatch.setattr(b, "build_nuts_population_data", lambda year=2013: pop)
    bio = pd.DataFrame(
        {"Municipal waste": [10.0, None, None], "Manure solid, liquid": [None, 1.0, 3.0]},
        index=["FR", "FR10", "FR21"],
    )
    out = b.disaggregate_nuts0(bio)
    assert out.at["FR10", "Municipal waste"] == pytest.approx(6.0)  # 60 % population
    assert out.at["FR21", "Municipal waste"] == pytest.approx(4.0)  # the rest
    assert out.loc[["FR10", "FR21"], "Municipal waste"].sum() == pytest.approx(10.0)
