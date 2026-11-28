from observatory.presentation.formatters import human_duration, remediation_display


def test_human_duration_is_compact_and_signed_input_is_safe():
    assert human_duration(-12472) == "3 ч 27 мин 52 с"
    assert human_duration(172800) == "2 д"
    assert human_duration(0) == "0 с"


def test_remediation_display_uses_publication_source():
    status, delta = remediation_display("fix_before_publication", -12472, "ghsa_published_at")
    assert status == "Исправление было доступно до публикации"
    assert delta == "За 3 ч 27 мин 52 с до публикации GHSA"
    status, delta = remediation_display("fix_after_publication", 172800, "nvd_published_at")
    assert status == "Исправление опубликовано после публикации уязвимости"
    assert delta == "2 д после публикации NVD"
