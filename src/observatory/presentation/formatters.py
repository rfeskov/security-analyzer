from __future__ import annotations


def human_duration(seconds: float) -> str:
    remaining = int(abs(seconds))
    days, remaining = divmod(remaining, 86400)
    hours, remaining = divmod(remaining, 3600)
    minutes, seconds = divmod(remaining, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days} д")
    if hours:
        parts.append(f"{hours} ч")
    if minutes:
        parts.append(f"{minutes} мин")
    if seconds or not parts:
        parts.append(f"{seconds} с")
    return " ".join(parts)


def publication_label(source: str) -> str:
    labels = {
        "ghsa_published_at": "публикации GHSA",
        "nvd_published_at": "публикации NVD",
    }
    return labels.get(source, "публикации")


def remediation_display(classification: str, delta: float | None, source: str) -> tuple[str, str]:
    if classification == "fix_before_publication":
        return (
            "Исправление было доступно до публикации",
            f"За {human_duration(delta or 0)} до {publication_label(source)}",
        )
    if classification == "fix_at_publication":
        return "Исправление доступно в момент публикации", "0 с"
    if classification == "fix_after_publication":
        return (
            "Исправление опубликовано после публикации уязвимости",
            f"{human_duration(delta or 0)} после {publication_label(source)}",
        )
    if classification == "fixed_release_time_unknown":
        return "Дата исправленного релиза неизвестна", "Недостаточно данных"
    if classification == "no_fixed_release_observed":
        return (
            "Исправленный релиз не обнаружен",
            "На дату окончания наблюдения",
        )
    return "Дата публикации неизвестна", "Недостаточно данных"
