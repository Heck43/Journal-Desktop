# Project Dependency Graph

- **Files indexed:** 66
- **Internal dependency edges:** 14
- **Entry points / Rules / Skills:** 10

## Entry Points & Key Roots
- `.agents/skills/anti-ai-slop/SKILL.md` (skill)
- `.agents/skills/codebase-graph/SKILL.md` (skill)
- `.agents/skills/codebase-graph/scripts/build_graph.py` (entry-point)
- `.agents/skills/git-feature-changelog/SKILL.md` (skill)
- `.agents/skills/git-feature-changelog/scripts/check_release_ready.py` (entry-point)
- `.agents/skills/project-onboarding/SKILL.md` (skill)
- `AGENTS.md` (rule)
- `cli.py` (entry-point)
- `scripts/build_exe.py` (entry-point)
- `src/main.py` (entry-point)

## Dependency Map (Mermaid)

```mermaid
flowchart LR
    N0["AGENTS.md"]
    N1["CHANGELOG.md"]
    N3["PROJECT_IDEA.md"]
    N4["README.md"]
    N8[".agents/skills/codebase-graph/SKILL.md"]
    N9[".agents/skills/codebase-graph/references/github-graph-tools.md"]
    N11[".agents/skills/git-feature-changelog/SKILL.md"]
    N13[".agents/skills/project-onboarding/SKILL.md"]
    N15["docs/ARCHITECTURE.md"]
    N16["docs/DEVELOPMENT.md"]
    N17["docs/ROADMAP.md"]
    N18["docs/SECURITY_VAULT_PLAN.md"]
    N0 --> N1
    N0 --> N3
    N0 --> N4
    N0 --> N15
    N1 --> N16
    N1 --> N17
    N1 --> N18
    N8 --> N9
    N11 --> N1
    N13 --> N1
    N13 --> N3
    N15 --> N17
    N15 --> N18
    N17 --> N18
```

## Nodes & Chains

### `AGENTS.md` (rule)
- **Depends on:** `CHANGELOG.md`, `PROJECT_IDEA.md`, `README.md`, `docs/ARCHITECTURE.md`

### `CHANGELOG.md` (doc)
- **Depends on:** `docs/DEVELOPMENT.md`, `docs/ROADMAP.md`, `docs/SECURITY_VAULT_PLAN.md`
- **Used by:** `.agents/skills/git-feature-changelog/SKILL.md`, `.agents/skills/project-onboarding/SKILL.md`, `AGENTS.md`

### `DESIGN.md` (doc)

### `PROJECT_IDEA.md` (doc)
- **Used by:** `.agents/skills/project-onboarding/SKILL.md`, `AGENTS.md`

### `README.md` (doc)
- **Used by:** `AGENTS.md`

### `cli.py` (entry-point)
- **Symbols:** `def print_methods_table`, `def resolve_token`, `def call_and_print`, `def run_interactive`, `def async_main`, `def main`
- **External:** `__future__`, `api`, `argparse`, `asyncio`, `collections`, `core`, `datetime`, `json`, `os`, `pathlib`, `storage`, `sys`, `typing`

### `pyproject.toml` (config)

### `.agents/skills/anti-ai-slop/SKILL.md` (skill)

### `.agents/skills/codebase-graph/SKILL.md` (skill)
- **Depends on:** `.agents/skills/codebase-graph/references/github-graph-tools.md`

### `.agents/skills/codebase-graph/references/github-graph-tools.md` (doc)
- **Used by:** `.agents/skills/codebase-graph/SKILL.md`

### `.agents/skills/codebase-graph/scripts/build_graph.py` (entry-point)
- **Symbols:** `def find_repo_root`, `def iter_project_files`, `def resolve_rel_path`, `def parse_python_file`, `def parse_js_file`, `def parse_markdown_file`, `def build_graph`, `def render_markdown`, `def query_node`, `def main`
- **External:** `__future__`, `argparse`, `ast`, `json`, `os`, `pathlib`, `re`, `typing`

### `.agents/skills/git-feature-changelog/SKILL.md` (skill)
- **Depends on:** `CHANGELOG.md`

### `.agents/skills/git-feature-changelog/scripts/check_release_ready.py` (entry-point)
- **Symbols:** `def run_git`, `def find_root`, `def main`
- **External:** `__future__`, `pathlib`, `subprocess`, `sys`

### `.agents/skills/project-onboarding/SKILL.md` (skill)
- **Depends on:** `CHANGELOG.md`, `PROJECT_IDEA.md`

### `anti-slop/audit-001-2026-12-15.md` (doc)

### `docs/ARCHITECTURE.md` (doc)
- **Depends on:** `docs/ROADMAP.md`, `docs/SECURITY_VAULT_PLAN.md`
- **Used by:** `AGENTS.md`

### `docs/DEVELOPMENT.md` (doc)
- **Used by:** `CHANGELOG.md`

### `docs/ROADMAP.md` (doc)
- **Depends on:** `docs/SECURITY_VAULT_PLAN.md`
- **Used by:** `CHANGELOG.md`, `docs/ARCHITECTURE.md`

### `docs/SECURITY_VAULT_PLAN.md` (doc)
- **Used by:** `CHANGELOG.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`

### `scripts/build_exe.py` (entry-point)
- **Symbols:** `def _generate_app_icon`, `def build_executable`, `def main`
- **External:** `PySide6`, `__future__`, `argparse`, `os`, `pathlib`, `subprocess`, `sys`

### `src/main.py` (entry-point)
- **Symbols:** `def _set_windows_app_id`, `def main`
- **External:** `PySide6`, `__future__`, `collections`, `ctypes`, `storage`, `sys`, `ui`

### `src/api/__init__.py` (python-module)

### `src/api/client.py` (python-module)
- **Symbols:** `class JournalApiClient`, `def aclose_result`
- **External:** `__future__`, `api`, `core`, `datetime`, `httpx`, `mimetypes`, `pathlib`, `pydantic`, `re`, `typing`

### `src/api/endpoints.py` (python-module)

### `src/api/exceptions.py` (python-module)
- **Symbols:** `class JournalApiError`, `class AuthenticationError`, `class RateLimitOrBlockedError`, `class ValidationResponseError`, `class AttachmentSecurityError`

### `src/api/homework_adapter.py` (python-module)
- **Symbols:** `class TopAcademyConnectorError`, `def _get_field`, `def _to_url`, `def _attachment_from_fields`, `def _normalise_item`, `def _validate_download_url`, `def _read_limited_stream`, `def _download_attachment_bytes`, `def _download_entry_attachments`, `def fetch_assignments`, `class TopAcademyAdapter`
- **External:** `__future__`, `api`, `core`, `dataclasses`, `hashlib`, `httpx`, `pathlib`, `re`, `typing`, `urllib`

### `src/api/schemas.py` (python-module)
- **Symbols:** `class AuthResponse`, `class ApiErrorPayload`, `class DiaryAttachment`, `class DiaryAssignment`, `class AssignmentInput`, `class AssignmentPatch`, `class ApproveRequest`, `class AssignmentOut`, `class UserInfo`, `class ScheduleLesson`, `class VisitRecord`
- **External:** `__future__`, `datetime`, `pydantic`, `typing`

### `src/core/__init__.py` (python-module)

### `src/core/config.py` (python-module)
- **Symbols:** `class Settings`
- **External:** `pathlib`, `pydantic_settings`

### `src/core/file_ingest.py` (python-module)
- **Symbols:** `class AttachmentAnalysis`, `class _HTMLTextParser`, `def safe_filename`, `def sha256_bytes`, `def attachment_storage_path`, `def resolve_storage_path`, `def guess_content_type`, `def _decode_text`, `def _trim_text`, `def _validate_office_archive`, `def _extract_pdf`, `def _extract_docx`, `def _extract_pptx`, `def _extract_xlsx`, `def _safe_archive_text`
- **External:** `__future__`, `core`, `dataclasses`, `docx`, `hashlib`, `html`, `io`, `mimetypes`, `openpyxl`, `pathlib`, `pptx`, `pypdf`, `re`, `zipfile`

### `src/services/__init__.py` (python-module)
- **External:** `services`

### `src/services/auth_service.py` (python-module)
- **Symbols:** `class AuthService`
- **External:** `__future__`, `api`, `collections`, `pydantic`, `typing`

### `src/services/homework_service.py` (python-module)
- **Symbols:** `class HomeworkResult`, `def _serialize_assignment_for_cache`, `class HomeworkService`
- **External:** `__future__`, `api`, `core`, `dataclasses`, `datetime`, `pathlib`, `pydantic`, `services`, `storage`, `typing`

### `src/services/progress_service.py` (python-module)
- **Symbols:** `class ProgressResult`, `class ProgressService`
- **External:** `__future__`, `api`, `dataclasses`, `datetime`, `pydantic`, `services`, `storage`

### `src/services/schedule_service.py` (python-module)
- **Symbols:** `class DataSource`, `class ScheduleResult`, `class ScheduleRange`, `class ScheduleService`
- **External:** `__future__`, `api`, `asyncio`, `collections`, `dataclasses`, `datetime`, `enum`, `pydantic`, `services`, `storage`

### `src/storage/__init__.py` (python-module)

### `src/storage/cache.py` (python-module)
- **Symbols:** `def default_cache_db_path`, `class CachedSnapshot`, `class LocalCacheStore`
- **External:** `__future__`, `dataclasses`, `datetime`, `json`, `os`, `pathlib`, `sqlite3`, `typing`

### `src/storage/db.py` (python-module)
- **Symbols:** `class Base`, `def get_db`
- **External:** `core`, `sqlalchemy`

### `src/storage/models.py` (python-module)
- **Symbols:** `def utc_now`, `class Assignment`, `class AssignmentAttachment`
- **External:** `datetime`, `sqlalchemy`, `storage`, `uuid`

### `src/storage/secrets.py` (python-module)
- **Symbols:** `class VaultError`, `class VaultLockedError`, `class VaultDecryptionError`, `class VaultFormatError`, `class Argon2Params`, `def _validate_int_range`, `class VaultEnvelope`, `def generate_salt`, `def generate_nonce`, `def derive_vault_key`, `def encrypt_vault_payload`, `def decrypt_vault_payload`, `def _decode_b64_field`, `def parse_vault_envelope`, `class KeyringBackend`
- **External:** `__future__`, `base64`, `binascii`, `core`, `cryptography`, `dataclasses`, `json`, `keyring`, `os`, `typing`

### `src/storage/vault.py` (python-module)
- **Symbols:** `def _validate_credentials`, `def _encode_credentials`, `def _decode_credentials`, `def _atomic_write_bytes`, `class EncryptedCredentialsVault`
- **External:** `__future__`, `json`, `logging`, `os`, `pathlib`, `storage`, `tempfile`

### `src/ui/__init__.py` (python-module)
- **External:** `ui`

### `src/ui/controller.py` (python-module)
- **Symbols:** `def default_vault_path`, `def default_attachments_dir`, `def _lesson_to_entry`, `def _visit_to_entry`, `def _assignment_to_entry`, `def _demo_schedule_entries`, `def _demo_visits`, `def _demo_assignments`, `class AppController`, `def format_exception_message`
- **External:** `PySide6`, `__future__`, `api`, `collections`, `core`, `datetime`, `logging`, `os`, `pathlib`, `services`, `storage`, `time`, `typing`, `ui`

### `src/ui/dashboard_view.py` (python-module)
- **Symbols:** `def _repolish`, `class _SparklineWidget`, `class DashboardView`
- **External:** `PySide6`, `__future__`, `collections`, `ui`

### `src/ui/homework_view.py` (python-module)
- **Symbols:** `def _make_doc_pixmap`, `class HomeworkEntry`, `def _matches_status_filter`, `def _matches_search`, `def _status_bucket`, `def _card_bucket`, `def _parse_deadline`, `def _is_overdue`, `def _format_short_date`, `def _sort_key`, `def _repolish`, `class _DropZoneFrame`, `class HomeworkSubmitDialog`, `class _HomeworkCard`, `class HomeworkView`
- **External:** `PySide6`, `__future__`, `collections`, `dataclasses`, `datetime`, `difflib`, `typing`, `ui`

### `src/ui/login_dialog.py` (python-module)
- **Symbols:** `class LoginDialog`
- **External:** `PySide6`, `__future__`, `typing`, `ui`

### `src/ui/main_window.py` (python-module)
- **Symbols:** `def _repolish`, `def _initials_from_title`, `def _make_nav_icon`, `class CommandPaletteDialog`, `class MainWindow`
- **External:** `PySide6`, `__future__`, `collections`, `typing`, `ui`

### `src/ui/motion.py` (python-module)
- **Symbols:** `class SmoothScroller`, `def install_smooth_scroll`, `class StackFadeTransition`
- **External:** `PySide6`, `__future__`

### `src/ui/progress_view.py` (python-module)
- **Symbols:** `class ProgressEntry`, `class _SubjectStats`, `def _parse_grades`, `def _is_absent`, `def _format_date`, `def _grade_color`, `def _plural`, `def _repolish`, `class ProgressView`
- **External:** `PySide6`, `__future__`, `collections`, `dataclasses`, `datetime`, `math`, `re`, `typing`, `ui`

### `src/ui/schedule_view.py` (python-module)
- **Symbols:** `class ScheduleEntry`, `def _repolish`, `def _format_time_span`, `def _lesson_count_label`, `class ScheduleView`
- **External:** `PySide6`, `__future__`, `collections`, `dataclasses`, `re`, `typing`, `ui`

### `src/ui/theme.py` (python-module)
- **Symbols:** `class ThemeTokens`, `def build_stylesheet`, `def apply_theme`, `def apply_pointing_cursors`
- **External:** `PySide6`, `__future__`, `dataclasses`

### `src/ui/workers.py` (python-module)
- **Symbols:** `def _get_shared_loop`, `class WorkerSignals`, `class AsyncWorker`
- **External:** `PySide6`, `__future__`, `asyncio`, `collections`, `inspect`, `logging`, `threading`, `typing`

### `tests/test_api_client.py` (python-module)
- **Symbols:** `def test_login_sets_token_and_sends_bearer_header`, `def test_get_schedule_validates_date_and_passes_query_param`, `def test_api_maps_401_and_429_to_safe_exceptions`, `def test_get_homeworks_list_supports_list_and_dict_payloads`
- **External:** `api`, `httpx`, `json`, `pytest`

### `tests/test_app_controller.py` (python-module)
- **Symbols:** `def qapp`, `def _wait_until`, `def _make_mock_client`, `def test_main_window_profile_status_and_views`, `def test_login_dialog_demo_requested_signal`, `def test_controller_demo_mode_populates_views_and_profile`, `def test_controller_vault_unlock_error_and_success`, `def test_controller_login_error_and_success`, `def test_controller_hides_unlock_toggle_and_handles_missing_vault`, `def test_controller_saves_credentials_and_auto_logins_on_startup`
- **External:** `PySide6`, `__future__`, `api`, `collections`, `httpx`, `os`, `pathlib`, `pytest`, `storage`, `ui`

### `tests/test_cache.py` (python-module)
- **Symbols:** `def test_local_cache_store_persists_across_restarts_and_prunes_expired`, `def test_local_cache_store_recovers_from_corrupt_json`, `def test_services_persist_to_sqlite_and_fallback_offline`, `def test_homework_cache_strips_attachment_raw_bytes`, `def test_controller_warm_loads_cached_views_on_startup`
- **External:** `PySide6`, `__future__`, `api`, `datetime`, `httpx`, `os`, `pathlib`, `pytest`, `services`, `sqlite3`, `storage`, `ui`

### `tests/test_file_ingest.py` (python-module)
- **Symbols:** `def test_text_code_attachment_is_extracted`, `def test_image_is_recognized_without_text_extraction`, `def test_zip_reads_safe_text_members_without_extracting_paths`, `def test_safe_filename_strips_traversal_and_controlled_paths`, `def test_extensionless_pdf_is_recognized_from_content_type`, `def test_zip_without_supported_text_files_is_not_marked_as_readable`, `def test_pdf_is_recognized_from_magic_bytes_when_cdn_omits_mime_type`, `def test_image_is_recognized_from_magic_bytes_when_named_bin`
- **External:** `core`, `io`, `zipfile`

### `tests/test_homework_adapter.py` (python-module)
- **Symbols:** `def test_normalise_top_academy_homework_item_preserves_source_id_and_attachment`, `def test_attachment_url_rejects_untrusted_host`, `def test_fetch_assignments_uses_bearer_token_and_deduplicates`, `def test_normalise_item_extracts_submitted_and_graded_statuses`, `def test_fetch_assignments_requires_token`, `def test_upload_file_posts_multipart_and_verifies_without_delete`, `def test_upload_file_refuses_existing_submission_without_mark_one`, `def test_submit_comment_replaces_mark_one_with_explicit_approval`
- **External:** `api`, `httpx`, `json`, `pytest`

### `tests/test_homework_drafts_attachments.py` (python-module)
- **Symbols:** `def _qapp`, `def test_homework_view_drafts_preserve_per_assignment_and_clear`, `def test_controller_persists_and_restores_homework_drafts_in_sqlite`, `def test_homework_service_inspect_attachment_extracts_text`, `def test_homework_view_attachment_preview_signal_and_dialog`, `def test_homework_service_download_attachment_to_disk_sniffs_extension`, `def test_homework_view_long_subject_and_attachment_do_not_overflow_width`, `def test_normalise_item_replaces_literal_null_theme`, `def test_homework_view_displays_subject_and_fuzzy_searches_middle_words`
- **External:** `PySide6`, `__future__`, `api`, `httpx`, `os`, `pathlib`, `pytest`, `services`, `storage`, `ui`

### `tests/test_homework_view.py` (python-module)
- **Symbols:** `def qapp`, `def _sample_entries`, `def test_homework_view_states_and_source_badge`, `def test_homework_card_grid_and_filtering`, `def test_homework_modal_submit_and_overwrite_confirmation`, `def test_homework_modal_feedback_and_submission_card`, `def test_homework_subject_filter_and_pill_counts`, `def test_login_dialog_error_display_and_mode_switch`, `def test_login_dialog_validation_loading_and_signals`
- **External:** `PySide6`, `__future__`, `collections`, `os`, `pytest`, `ui`

### `tests/test_motion.py` (python-module)
- **Symbols:** `def qapp`, `def _wait_ms`, `def _wheel_event`, `def test_smooth_scroller_sets_per_pixel_and_interpolates_wheel`, `def test_stack_fade_transition_cleans_up_opacity_effect`, `def test_main_window_section_switch_animates_and_clears_effect`
- **External:** `PySide6`, `__future__`, `collections`, `os`, `pytest`, `ui`

### `tests/test_progress_view.py` (python-module)
- **Symbols:** `def qapp`, `def _sample_entries`, `def test_progress_view_states_and_source_badge`, `def test_progress_view_summary_stats_and_table`, `def test_progress_view_subject_selection_scopes_journal_and_metrics`, `def test_progress_view_subject_search_and_mode_pills`, `def test_schedule_view_date_navigation`, `def test_schedule_view_week_toolbar_strip_and_week_crossing`, `def test_schedule_view_two_column_timeline_and_day_summary`, `def test_progress_view_subject_rows_show_all_subjects_and_scale`
- **External:** `PySide6`, `__future__`, `collections`, `os`, `pytest`, `ui`

### `tests/test_schedule_modes.py` (python-module)
- **Symbols:** `def _qapp`, `def _entry`, `def test_schedule_view_month_grid_highlights_lesson_days_and_opens_day`, `def test_schedule_view_week_mode_columns_and_period_navigation`, `def test_schedule_service_get_range_uses_cache_for_past_days_and_reports_failures`, `def test_controller_demo_mode_fills_month_and_week_views`, `def test_schedule_view_merges_periods_so_switching_week_and_month_never_reloads`, `def test_controller_keeps_online_badge_when_revisiting_fresh_day`
- **External:** `PySide6`, `__future__`, `api`, `httpx`, `os`, `pathlib`, `pytest`, `services`, `storage`, `ui`

### `tests/test_secrets.py` (python-module)
- **Symbols:** `class InMemoryKeyring`, `def test_secret_storage_saves_reads_and_deletes_token`, `def test_secret_storage_rejects_empty_values`, `def test_secret_storage_saves_reads_and_deletes_credentials`
- **External:** `keyring`, `pytest`, `storage`

### `tests/test_services.py` (python-module)
- **Symbols:** `def test_strict_schemas_validate_and_ignore_extra_fields`, `def test_strict_schemas_reject_invalid_payloads`, `def test_auth_service_login_keeps_token_in_ram_and_does_not_log_secrets`, `def test_auth_service_401_triggers_reauth_once_and_retries`, `def test_auth_service_401_without_reauth_or_empty_token_raises`, `def test_schedule_service_online_and_cache_fallback`, `def test_schedule_service_rejects_invalid_payload`, `def test_progress_service_fetches_and_validates_visits`, `def test_progress_service_rejects_invalid_payload`, `def test_homework_service_fetch_and_submit_comment`
- **External:** `api`, `httpx`, `json`, `logging`, `pydantic`, `pytest`, `services`

### `tests/test_ui_smoke.py` (python-module)
- **Symbols:** `def qapp`, `def _run_worker_and_wait`, `def test_main_window_navigation_and_theme`, `def test_login_dialog_modes_validation_and_loading`, `def test_schedule_view_states_and_source_indicator`, `def test_async_worker_success_and_error`, `def test_async_worker_reuses_persistent_event_loop`, `def test_linear_dark_theme_tokens_and_stylesheet`, `def test_main_window_rail_top_bar_avatar_and_refresh`, `def test_command_palette_filtering_navigation_execution_and_empty_noop`, `def test_f5_shortcut_refreshes_only_active_view`, `def test_antislop_ui_polish_and_affordances`
- **External:** `PySide6`, `__future__`, `asyncio`, `collections`, `os`, `pytest`, `ui`

### `tests/test_vault.py` (python-module)
- **Symbols:** `def _read_vault_json`, `def _write_vault_json`, `def test_vault_create_lock_unlock_save_load_lifecycle`, `def test_vault_wrong_master_password_raises_decryption_error`, `def test_vault_corrupted_ciphertext_or_auth_tag_mismatch`, `def test_vault_tampered_version_and_kdf_params`, `def test_vault_atomic_write_preserves_existing_file_on_failure`, `def test_vault_logs_and_exceptions_never_leak_secrets`
- **External:** `base64`, `json`, `logging`, `os`, `pathlib`, `pytest`, `storage`
