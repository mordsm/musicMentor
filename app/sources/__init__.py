"""Melody source adapters."""

from .interfaces import MelodySourceAdapter
from .fixtures import FixtureMelodySource
from .corpus import load_combined_fixture_mutopia_corpus, load_fixture_corpus, load_mutopia_corpus
from .corpus_policy import (
    MUTOPIA_EXPANSION_STAGES,
    CorpusExpansionStage,
    CorpusExpansionStatus,
    corpus_expansion_policy_to_dict,
    evaluate_mutopia_expansion_status,
)
from .index import (
    LocalMelodyIndex,
    MelodyIndexEntry,
    build_local_melody_index,
    load_local_melody_index_record,
    save_local_melody_index,
)
from .metadata import SourceMetadata, attach_source_metadata, normalize_source_metadata, rights_status_from_license
from .mutopia import (
    MUTOPIA_ALLOWLIST,
    MUTOPIA_LICENSE_SUMMARY,
    MutopiaAllowlistEntry,
    get_mutopia_allowlist_entry,
    ingest_mutopia_allowlist,
    ingest_mutopia_allowlist_entry,
    mutopia_allowlist_to_dict,
)
from .network_sources import MUTOPIA_NETWORK_SOURCE, NETWORK_SOURCE_CANDIDATES, NetworkSourceCandidate, network_source_catalog_to_dict
from .directory import (
    DirectoryIngestionError,
    DirectoryIngestionResult,
    directory_ingestion_result_to_dict,
    discover_score_files,
    load_melody_directory,
)
from .midi_adapter import MidiSourceAdapter
from .musicxml_adapter import MusicXMLSourceAdapter
from .quality import SourceQualityIssue, SourceQualitySeverity, format_quality_report, has_quality_errors, validate_melody_source
from .sync_manifest import (
    CorpusSyncManifest,
    CorpusSyncManifestEntry,
    check_corpus_sync_manifest_record,
    build_mutopia_sync_manifest,
    diff_corpus_sync_manifest_records,
    load_corpus_sync_manifest_record,
    save_corpus_sync_manifest,
)

__all__ = [
	"DirectoryIngestionError",
	"DirectoryIngestionResult",
	"LocalMelodyIndex",
	"MelodyIndexEntry",
	"MelodySourceAdapter",
	"FixtureMelodySource",
	"MidiSourceAdapter",
	"MusicXMLSourceAdapter",
	"MUTOPIA_NETWORK_SOURCE",
	"MUTOPIA_ALLOWLIST",
	"MUTOPIA_EXPANSION_STAGES",
	"MUTOPIA_LICENSE_SUMMARY",
	"NETWORK_SOURCE_CANDIDATES",
	"MutopiaAllowlistEntry",
	"NetworkSourceCandidate",
	"SourceQualityIssue",
	"SourceQualitySeverity",
	"SourceMetadata",
	"CorpusSyncManifest",
	"CorpusSyncManifestEntry",
	"CorpusExpansionStage",
	"CorpusExpansionStatus",
	"attach_source_metadata",
	"check_corpus_sync_manifest_record",
	"build_local_melody_index",
	"build_mutopia_sync_manifest",
	"corpus_expansion_policy_to_dict",
	"diff_corpus_sync_manifest_records",
	"directory_ingestion_result_to_dict",
	"discover_score_files",
	"format_quality_report",
	"evaluate_mutopia_expansion_status",
	"get_mutopia_allowlist_entry",
	"has_quality_errors",
	"ingest_mutopia_allowlist",
	"ingest_mutopia_allowlist_entry",
	"load_melody_directory",
	"load_local_melody_index_record",
	"load_corpus_sync_manifest_record",
	"load_combined_fixture_mutopia_corpus",
	"load_fixture_corpus",
	"load_mutopia_corpus",
	"normalize_source_metadata",
	"network_source_catalog_to_dict",
	"mutopia_allowlist_to_dict",
	"rights_status_from_license",
	"save_local_melody_index",
	"save_corpus_sync_manifest",
	"validate_melody_source",
]
