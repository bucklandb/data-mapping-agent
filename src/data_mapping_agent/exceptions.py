"""Custom exceptions for data-mapping-agent."""


class DataMappingError(Exception):
    """Base exception for known errors in the data mapping workflow."""


class CsvReadError(DataMappingError):
    """Raised when CSV reading fails or input validation fails."""


class TargetTermsError(DataMappingError):
    """Raised when target terms CSV is invalid."""


class CandidateGenerationError(DataMappingError):
    """Raised when candidate generation fails."""


class LlmResponseError(DataMappingError):
    """Raised when LLM response is invalid or API fails."""


class SchemaValidationError(DataMappingError):
    """Raised when mapping schema validation fails."""


class OutputWriteError(DataMappingError):
    """Raised when output files cannot be written."""
