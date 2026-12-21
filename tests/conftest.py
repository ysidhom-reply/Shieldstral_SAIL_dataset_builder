import pytest

from dataset_builder.config import PathsCfg, load_config


@pytest.fixture
def cfg(tmp_path):
    """The real config, with every path redirected into a temp folder. `unified` is switched off:
    the tests read the old bipia files they write themselves, never the Hub (the unified source
    has its own tests). `attack_victim` is off too: the fake scorers use the 0.5 threshold, and
    `pooled` is off: the per-pair tests run the original mode (the pooled tests switch it on)."""
    base = load_config()
    paths = PathsCfg(**{k: tmp_path / k for k in base.paths.model_dump()})
    tf = base.textfooler.model_copy(
        update={"attack_victim": None, "pooled": None, "drop_list": None}
    )  # fakes work at 0.5
    return base.model_copy(update={"paths": paths, "unified": None, "textfooler": tf})
