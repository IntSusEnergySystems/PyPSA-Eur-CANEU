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
