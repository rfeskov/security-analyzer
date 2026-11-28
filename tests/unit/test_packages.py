from observatory.collectors.ghsa import affects_query
from observatory.normalization.packages import normalize_purl, package_name, purl_from_ecosystem


def test_pypi_names_are_canonicalized():
    assert package_name("pkg:pypi/Django") == "django"
    assert normalize_purl("pkg:pypi/My_Package") == "pkg:pypi/my-package"
    assert purl_from_ecosystem("pip", "Demo") == "pkg:pypi/demo"


def test_ghsa_affects_query_preserves_common_pypi_spellings():
    assert affects_query("peppol-py") == "peppol-py,peppol.py,peppol_py"
    assert affects_query("django") == "django"
