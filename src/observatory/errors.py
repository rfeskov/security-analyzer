class ObservatoryError(Exception):
    pass


class ConfigurationError(ObservatoryError):
    pass


class CollectionError(ObservatoryError):
    pass


class SnapshotError(ObservatoryError):
    pass


class ValidationFailed(ObservatoryError):
    pass
