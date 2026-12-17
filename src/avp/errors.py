"""Application error hierarchy. The service layer maps these to a consistent
JSON envelope: {"error": {"code", "message", "detail"}}."""


class AVPError(Exception):
    code = "AVP_ERROR"
    status = 400
    message = "Application error"

    def __init__(self, detail: str | None = None, **extra):
        self.detail = detail or self.message
        self.extra = extra
        super().__init__(self.detail)

    def envelope(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "detail": self.detail,
                **({"extra": self.extra} if self.extra else {}),
            }
        }


class NotFoundError(AVPError):
    code = "NOT_FOUND"
    status = 404
    message = "Resource not found"


class AlreadyExistsError(AVPError):
    code = "ALREADY_EXISTS"
    status = 409
    message = "Resource already exists"


class InvalidTransitionError(AVPError):
    code = "INVALID_TRANSITION"
    status = 409
    message = "State transition rejected by the state machine"


class InvalidStateValueError(AVPError):
    code = "INVALID_STATE_VALUE"
    status = 422
    message = "Value not in the approved enum set"


class AllowanceExhaustedError(AVPError):
    code = "ALLOWANCE_EXHAUSTED"
    status = 409
    message = "Applicable allowance window is exhausted; operation refused pre-flight"


class PaidOperationsDisabled(AVPError):
    code = "PAID_OPS_DISABLED"
    status = 403
    message = (
        "Paid operations are structurally blocked while paid_ops_enabled=false; "
        "enabling requires an explicit owner ceremony"
    )


class LicenseMetadataRequired(AVPError):
    code = "LICENSE_METADATA_REQUIRED"
    status = 422
    message = "Imported assets require license metadata before VALIDATED"


class OperationInFlightError(AVPError):
    code = "OPERATION_IN_FLIGHT"
    status = 409
    message = "Operation key is in flight; reconcile instead of blind retry"


# -- M2 Content Intelligence ------------------------------------------------

class ManifestInvalid(AVPError):
    """A manifest failed validation; it cannot proceed as production-ready.
    `extra` carries the full actionable error list."""
    code = "MANIFEST_INVALID"
    status = 422
    message = "Manifest failed validation; errors identify object and field"


class ProfileDefinitionError(AVPError):
    """A production profile definition does not satisfy the required structure."""
    code = "PROFILE_DEFINITION_INVALID"
    status = 422
    message = "Profile definition does not satisfy the required structure"


class ProviderNotConnected(AVPError):
    """The provider lane is declared in PROVIDER_CONTRACTS but no adapter is
    connected (no live call is possible)."""
    code = "PROVIDER_NOT_CONNECTED"
    status = 409
    message = "Provider lane is declared but not connected; no adapter exists"


class ContentStateError(AVPError):
    """A content-intelligence operation was attempted from a job state that
    does not allow it (STATE_MACHINE-aligned guard)."""
    code = "CONTENT_STATE_REJECTED"
    status = 409
    message = "Content operation not allowed from the job's current state"


# -- M3 Characters & Creative Providers --------------------------------------

class GenerationStateError(AVPError):
    """A generation-request transition is not part of the approved request
    lifecycle (M3 directive §6)."""
    code = "GENERATION_STATE_REJECTED"
    status = 409
    message = "Generation request transition rejected by the request lifecycle"


class ProviderCapabilityError(AVPError):
    """A generation request asks for something the provider declaration does
    not advertise (directive §5: never advertise unsupported capabilities)."""
    code = "PROVIDER_CAPABILITY_MISMATCH"
    status = 422
    message = "Provider declaration does not support the requested capability"


class RightsProhibitedError(AVPError):
    """A referenced subject carries rights_status=PROHIBITED; the operation
    is refused (directive §7)."""
    code = "RIGHTS_PROHIBITED"
    status = 409
    message = "Referenced subject is marked PROHIBITED; operation refused"


class RightsEvidenceRequired(AVPError):
    """CLEARED was asserted without supporting rights evidence (directive §7:
    never mark assets CLEARED without evidence)."""
    code = "RIGHTS_EVIDENCE_REQUIRED"
    status = 422
    message = "Rights status CLEARED requires supporting rights evidence"


class CharacterVersionStateError(AVPError):
    """A character-version status transition is not allowed (e.g. approving
    a FROZEN version; DATA_MODEL §3.7 freeze rule)."""
    code = "CHARACTER_VERSION_STATE_REJECTED"
    status = 409
    message = "Character version status transition rejected"


# -- M4 Media Engineering & Rendering -----------------------------------------

class MediaInspectionError(AVPError):
    """ffprobe failed or returned unusable output for a media object."""
    code = "MEDIA_INSPECTION_FAILED"
    status = 422
    message = "Media inspection failed; the object may be missing or corrupt"


class MediaInvalidError(AVPError):
    """A media object failed compatibility validation. `extra['errors']`
    carries the actionable error list."""
    code = "MEDIA_INVALID"
    status = 422
    message = "Media validation failed; errors identify object and problem"


class TimelineInvalidError(AVPError):
    """A timeline document failed validation. `extra['errors']` carries the
    actionable error list (object + field per error)."""
    code = "TIMELINE_INVALID"
    status = 422
    message = "Timeline validation failed; errors identify object and field"


class RenderStateError(AVPError):
    """A render transition is not part of the approved render lifecycle."""
    code = "RENDER_STATE_REJECTED"
    status = 409
    message = "Render transition rejected by the render lifecycle"


class RenderFailedError(AVPError):
    """The FFmpeg render process failed or its output did not validate. The
    render is recorded FAILED; nothing is registered as complete."""
    code = "RENDER_FAILED"
    status = 500
    message = "Render execution failed; see the render record for details"


class SubtitleTimingError(AVPError):
    """A subtitle track lacks a real timing source (measured/imported);
    estimated timing is refused (M4 directive §6)."""
    code = "SUBTITLE_TIMING_UNAVAILABLE"
    status = 422
    message = "No valid timing source for subtitles; production-ready output refused"


# -- P3 / M5 QA, review, revision and approval ---------------------------------

class ApprovalBlockedError(AVPError):
    """An approval gate refused the decision: unresolved BLOCKER findings, an
    unresolved revision against the render, or a FAILED latest QA report.
    `extra` carries the ids that explain the refusal."""
    code = "APPROVAL_BLOCKED"
    status = 409
    message = "Approval refused by the quality gate; see detail for the blockers"


class ApprovalStateError(AVPError):
    """An approval lifecycle transition is not allowed (e.g. verifying a
    non-ACTIVE approval)."""
    code = "APPROVAL_STATE_REJECTED"
    status = 409
    message = "Approval transition rejected by the approval lifecycle"


class ApprovalVerificationFailed(AVPError):
    """Consumption-time checksum/identity verification failed; the approval
    has been invalidated (tamper rejection)."""
    code = "APPROVAL_VERIFICATION_FAILED"
    status = 422
    message = "Approved render verification failed; approval invalidated"


# -- P4 distribution -------------------------------------------------------------

class DistributionStateError(AVPError):
    """A distribution-lifecycle transition is not allowed (e.g. confirming an
    already-confirmed package, cancelling after upload initiation)."""
    code = "DISTRIBUTION_STATE_REJECTED"
    status = 409
    message = "Distribution transition rejected by the distribution lifecycle"


class DistributionNotApprovedError(AVPError):
    """The render has no valid ACTIVE approval binding, or the approval was
    invalidated (e.g. by a newer render). Distribution consumes only exact
    approved renders."""
    code = "DISTRIBUTION_NOT_APPROVED"
    status = 409
    message = "Render is not eligible for distribution; no valid approval binding"


class DistributionRenderUnavailableError(AVPError):
    """The approved render's bytes failed consumption-time verification
    (missing, corrupted, identity mismatch). `extra['reason']` is one of
    OUTPUT_FILE_MISSING | CONSUMPTION_CHECKSUM_MISMATCH | RENDER_IDENTITY_MISMATCH."""
    code = "DISTRIBUTION_RENDER_UNAVAILABLE"
    status = 422
    message = "Approved render failed verification; distribution refused"


class DistributionMetadataInvalid(AVPError):
    """Distribution metadata failed validation. `extra['errors']` carries the
    actionable error list (field + problem)."""
    code = "DISTRIBUTION_METADATA_INVALID"
    status = 422
    message = "Distribution metadata failed validation; errors identify field and problem"


class DistributionAlreadyCompletedError(AVPError):
    """This exact intended publication already completed; retry/refuse rather
    than duplicate. A corrected publication requires a new metadata revision."""
    code = "DISTRIBUTION_ALREADY_COMPLETED"
    status = 409
    message = "This publication already completed for the same render and metadata"


class DistributionUploadRefusedError(AVPError):
    """Upload initiation refused by an operator-control guard: settings not
    confirmed, preflight not passed, an unresolved outcome, or an in-flight
    attempt. Never refuse silently - the reason is always in detail."""
    code = "DISTRIBUTION_UPLOAD_REFUSED"
    status = 409
    message = "Upload initiation refused by the operator-control gate"


class DistributionOAuthError(AVPError):
    """OAuth authorization flow rejected or failed (bad state, denied grant,
    token endpoint error). No credentials were stored."""
    code = "DISTRIBUTION_OAUTH_REJECTED"
    status = 409
    message = "OAuth authorization flow failed; no credentials stored"
