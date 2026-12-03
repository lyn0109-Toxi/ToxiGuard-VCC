"""Offline checks for candidate scoping and protection of existing method records."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analytical_intake import TEST_CRITERIA, build_plan, existing_conflicts
from analytical_workspace import CATALOG, new_workspace, select_tests


def main():
    api = build_plan("api", chemical_name="  Acetaminophen  ")
    assert api.context["name"] == api.context["api_name"] == "Acetaminophen"
    assert "residual_solvents" in api.candidates and "dissolution" not in api.candidates
    excipient = build_plan("excipient", chemical_name="Lactose")
    assert "api_name" not in excipient.context and "assay" not in excipient.candidates
    unidentified = build_plan("finished_product", manufacturer="Sample manufacturer")
    assert not unidentified.identified and "dissolution" not in unidentified.candidates
    unknown = build_plan("finished_product", product_name="Sample product")
    assert unknown.identified and "sterility" not in unknown.candidates
    oral = build_plan("finished_product", product_name="Sample oral", form="modified_release")
    sterile = build_plan("finished_product", product_name="Sample injection", form="sterile")
    assert "dissolution" in oral.candidates and "sterility" not in oral.candidates
    assert "sterility" in sterile.candidates and "dissolution" not in sterile.candidates
    for p in (api, excipient, unidentified, unknown, oral, sterile):
        assert set(p.candidates) <= CATALOG.keys() & TEST_CRITERIA.keys()
    for kind in ("api", "finished_product"):
        try:
            build_plan(kind)
        except ValueError:
            pass
        else:
            raise AssertionError("Blank identity must not produce a plan")
    workspace = new_workspace()
    assert not existing_conflicts(api, workspace)
    workspace["product"].update(api.context)
    select_tests(workspace, ["assay"])
    assert not existing_conflicts(build_plan("api", chemical_name="acetaminophen"), workspace)
    assert existing_conflicts(oral, workspace)
    assert existing_conflicts(build_plan("api", chemical_name="Metformin"), workspace)
    assert workspace["product"]["name"] == "Acetaminophen" and workspace["selected"] == ["assay"]
    workspace["product"]["market"] = "Korea"
    assert existing_conflicts(build_plan("api", chemical_name="Acetaminophen", market="USA"), workspace)
    print("Analytical intake scoping and identity safeguards passed")


if __name__ == "__main__":
    main()
