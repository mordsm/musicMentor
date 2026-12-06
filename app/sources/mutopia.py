"""Allowlisted Mutopia ingestion for approved MIDI URLs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.melody.models import Melody
from app.sources.metadata import SourceMetadata, attach_source_metadata
from app.sources.network_sources import MUTOPIA_NETWORK_SOURCE
from app.sources.remote_adapter import RemoteMelodyAdapter

MUTOPIA_LICENSE_SUMMARY = "Creative Commons free cultural work license via Mutopia Project"
MUTOPIA_PUBLIC_DOMAIN_SUMMARY = "Public Domain via Mutopia Project"


@dataclass(frozen=True)
class MutopiaAllowlistEntry:
    entry_id: str
    title: str
    composer: str | None
    midi_url: str
    collection: str
    license: str
    attribution: str

    def to_dict(self) -> dict[str, object]:
        return {
            "entry_id": self.entry_id,
            "title": self.title,
            "composer": self.composer,
            "midi_url": self.midi_url,
            "collection": self.collection,
            "license": self.license,
            "attribution": self.attribution,
        }


MUTOPIA_ALLOWLIST: tuple[MutopiaAllowlistEntry, ...] = (
    MutopiaAllowlistEntry(
        entry_id="amazing-mutopia",
        title="Amazing Grace",
        composer="Traditional",
        midi_url="https://www.mutopiaproject.org/ftp/Traditional/amazing-mutopia/amazing-mutopia.mid",
        collection="Traditional/amazing-mutopia",
        license="Creative Commons Attribution-ShareAlike 3.0 via Mutopia Project",
        attribution="Mutopia Project: Amazing Grace, Traditional",
    ),
    MutopiaAllowlistEntry(
        entry_id="greensleeves-hymntune",
        title="Greensleeves (hymntune)",
        composer="Traditional",
        midi_url="https://www.mutopiaproject.org/ftp/Traditional/greensleeves/greensleeves.mid",
        collection="Traditional/greensleeves",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Greensleeves (hymntune), Traditional",
    ),
    MutopiaAllowlistEntry(
        entry_id="first-noel",
        title="The First Noel (hymntune)",
        composer="Traditional",
        midi_url="https://www.mutopiaproject.org/ftp/Traditional/first_noel/first_noel.mid",
        collection="Traditional/first_noel",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: The First Noel (hymntune), Traditional",
    ),
    MutopiaAllowlistEntry(
        entry_id="the-holly-and-the-ivy",
        title="The Holly and the Ivy",
        composer="Traditional",
        midi_url="https://www.mutopiaproject.org/ftp/Traditional/thehollyandtheivy/thehollyandtheivy.mid",
        collection="Traditional/thehollyandtheivy",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: The Holly and the Ivy, Traditional",
    ),
    MutopiaAllowlistEntry(
        entry_id="soldiers-joy",
        title="Soldier's Joy",
        composer="Traditional",
        midi_url="https://www.mutopiaproject.org/ftp/Traditional/soldiers-joy/soldiers-joy.mid",
        collection="Traditional/soldiers-joy",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Soldier's Joy, Traditional",
    ),
    MutopiaAllowlistEntry(
        entry_id="terra-beata",
        title="Terra Beata (hymntune)",
        composer="Traditional",
        midi_url="https://www.mutopiaproject.org/ftp/Traditional/terra_beata/terra_beata.mid",
        collection="Traditional/terra_beata",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Terra Beata (hymntune), Traditional",
    ),
    MutopiaAllowlistEntry(
        entry_id="st-agnes",
        title="St. Agnes (hymntune)",
        composer="J. B. Dykes",
        midi_url="https://www.mutopiaproject.org/ftp/DykesJB/st_agnes/st_agnes.mid",
        collection="DykesJB/st_agnes",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: St. Agnes (hymntune), J. B. Dykes",
    ),
    MutopiaAllowlistEntry(
        entry_id="irby",
        title="Irby (hymntune)",
        composer="H. J. Gauntlett",
        midi_url="https://www.mutopiaproject.org/ftp/GauntlettHJ/irby/irby.mid",
        collection="GauntlettHJ/irby",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Irby (hymntune), H. J. Gauntlett",
    ),
    MutopiaAllowlistEntry(
        entry_id="italian-hymn",
        title="Italian Hymn (hymntune)",
        composer="Felice de Giardini",
        midi_url="https://www.mutopiaproject.org/ftp/GiardiniFd/italian_hymn/italian_hymn.mid",
        collection="GiardiniFd/italian_hymn",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Italian Hymn (hymntune), Felice de Giardini",
    ),
    MutopiaAllowlistEntry(
        entry_id="azmon",
        title="Azmon (hymntune)",
        composer="C. G. Glaser",
        midi_url="https://www.mutopiaproject.org/ftp/GlaserCG/azmon/azmon.mid",
        collection="GlaserCG/azmon",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Azmon (hymntune), C. G. Glaser",
    ),
    MutopiaAllowlistEntry(
        entry_id="lauda-anima",
        title="Lauda Anima (hymntune)",
        composer="J. Goss",
        midi_url="https://www.mutopiaproject.org/ftp/GossJ/lauda_anima/lauda_anima.mid",
        collection="GossJ/lauda_anima",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Lauda Anima (hymntune), J. Goss",
    ),
    MutopiaAllowlistEntry(
        entry_id="gloria-patri-greatorex",
        title="Gloria Patri (Greatorex) (hymntune)",
        composer="H. W. Greatorex",
        midi_url="https://www.mutopiaproject.org/ftp/GreatorexHW/gloria_patri_greatorex/gloria_patri_greatorex.mid",
        collection="GreatorexHW/gloria_patri_greatorex",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Gloria Patri (Greatorex) (hymntune), H. W. Greatorex",
    ),
    MutopiaAllowlistEntry(
        entry_id="old-113th",
        title="Old 113th (hymntune)",
        composer="M. Greiter",
        midi_url="https://www.mutopiaproject.org/ftp/GreiterM/old_113th/old_113th.mid",
        collection="GreiterM/old_113th",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Old 113th (hymntune), M. Greiter",
    ),
    MutopiaAllowlistEntry(
        entry_id="stille-nacht",
        title="Stille Nacht (hymntune)",
        composer="F. X. Gruber",
        midi_url="https://www.mutopiaproject.org/ftp/GruberFX/stille_nacht/stille_nacht.mid",
        collection="GruberFX/stille_nacht",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Stille Nacht (hymntune), F. X. Gruber",
    ),
    MutopiaAllowlistEntry(
        entry_id="antioch",
        title="Antioch (hymntune)",
        composer="G. F. Handel",
        midi_url="https://www.mutopiaproject.org/ftp/HandelGF/antioch/antioch.mid",
        collection="HandelGF/antioch",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Antioch (hymntune), G. F. Handel",
    ),
    MutopiaAllowlistEntry(
        entry_id="lyons",
        title="Lyons (hymntune)",
        composer="J. M. Haydn",
        midi_url="https://www.mutopiaproject.org/ftp/HaydnJM/lyons/lyons.mid",
        collection="HaydnJM/lyons",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Lyons (hymntune), J. M. Haydn",
    ),
    MutopiaAllowlistEntry(
        entry_id="cranham",
        title="Cranham (hymntune)",
        composer="G. T. Holst",
        midi_url="https://www.mutopiaproject.org/ftp/HolstGT/cranham/cranham.mid",
        collection="HolstGT/cranham",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Cranham (hymntune), G. T. Holst",
    ),
    MutopiaAllowlistEntry(
        entry_id="fillmore",
        title="Fillmore (hymntune)",
        composer="J. Inalls",
        midi_url="https://www.mutopiaproject.org/ftp/InallsJ/fillmore/fillmore.mid",
        collection="InallsJ/fillmore",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Fillmore (hymntune), J. Inalls",
    ),
    MutopiaAllowlistEntry(
        entry_id="galilee-jude",
        title="Galilee (hymntune)",
        composer="W. H. Jude",
        midi_url="https://www.mutopiaproject.org/ftp/JudeWH/galilee_jude/galilee_jude.mid",
        collection="JudeWH/galilee_jude",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Galilee (hymntune), W. H. Jude",
    ),
    MutopiaAllowlistEntry(
        entry_id="blessed-assurance",
        title="Blessed Assurance (hymntune)",
        composer="P. P. Knapp",
        midi_url="https://www.mutopiaproject.org/ftp/KnappPP/blessed_assurance/blessed_assurance.mid",
        collection="KnappPP/blessed_assurance",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Blessed Assurance (hymntune), P. P. Knapp",
    ),
    MutopiaAllowlistEntry(
        entry_id="dix",
        title="Dix (hymntune)",
        composer="C. Kocher",
        midi_url="https://www.mutopiaproject.org/ftp/KocherC/dix/dix.mid",
        collection="KocherC/dix",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Dix (hymntune), C. Kocher",
    ),
    MutopiaAllowlistEntry(
        entry_id="franconia",
        title="Franconia (hymntune)",
        composer="J. B. Koenig",
        midi_url="https://www.mutopiaproject.org/ftp/KoenigJB/franconia/franconia.mid",
        collection="KoenigJB/franconia",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Franconia (hymntune), J. B. Koenig",
    ),
    MutopiaAllowlistEntry(
        entry_id="hanson-place",
        title="Hanson Place (hymntune)",
        composer="R. Lowry",
        midi_url="https://www.mutopiaproject.org/ftp/LowryR/hanson_place/hanson_place.mid",
        collection="LowryR/hanson_place",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Hanson Place (hymntune), R. Lowry",
    ),
    MutopiaAllowlistEntry(
        entry_id="ein-feste-burg",
        title="Ein' Feste Burg (hymntune)",
        composer="M. Luther",
        midi_url="https://www.mutopiaproject.org/ftp/LutherM/ein_feste_burg/ein_feste_burg.mid",
        collection="LutherM/ein_feste_burg",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Ein' Feste Burg (hymntune), M. Luther",
    ),
    MutopiaAllowlistEntry(
        entry_id="angels-story",
        title="Angel's Story (hymntune)",
        composer="A. H. Mann",
        midi_url="https://www.mutopiaproject.org/ftp/MannAH/angels_story/angels_story.mid",
        collection="MannAH/angels_story",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Angel's Story (hymntune), A. H. Mann",
    ),
    MutopiaAllowlistEntry(
        entry_id="dundee",
        title="Dundee (hymntune)",
        composer="Anonymous",
        midi_url="https://www.mutopiaproject.org/ftp/Anonymous/dundee/dundee.mid",
        collection="Anonymous/dundee",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Dundee (hymntune), Anonymous",
    ),
    MutopiaAllowlistEntry(
        entry_id="ellacombe",
        title="Ellacombe (hymntune)",
        composer="Anonymous",
        midi_url="https://www.mutopiaproject.org/ftp/Anonymous/ellacombe/ellacombe.mid",
        collection="Anonymous/ellacombe",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Ellacombe (hymntune), Anonymous",
    ),
    MutopiaAllowlistEntry(
        entry_id="new-britain",
        title="New Britain (hymntune)",
        composer="Anonymous",
        midi_url="https://www.mutopiaproject.org/ftp/Anonymous/new_britain/new_britain.mid",
        collection="Anonymous/new_britain",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: New Britain (hymntune), Anonymous",
    ),
    MutopiaAllowlistEntry(
        entry_id="von-himmel-hoch",
        title="Von Himmel Hoch (hymntune)",
        composer="Anonymous",
        midi_url="https://www.mutopiaproject.org/ftp/Anonymous/von_himmel_hoch/von_himmel_hoch.mid",
        collection="Anonymous/von_himmel_hoch",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Von Himmel Hoch (hymntune), Anonymous",
    ),
    MutopiaAllowlistEntry(
        entry_id="bradbury",
        title="Bradbury (hymntune)",
        composer="W. B. Bradbury",
        midi_url="https://www.mutopiaproject.org/ftp/BradburyWB/bradbury/bradbury.mid",
        collection="BradburyWB/bradbury",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Bradbury (hymntune), W. B. Bradbury",
    ),
    MutopiaAllowlistEntry(
        entry_id="he-leadeth-me",
        title="He Leadeth Me (hymntune)",
        composer="W. B. Bradbury",
        midi_url="https://www.mutopiaproject.org/ftp/BradburyWB/he_leadeth_me/he_leadeth_me.mid",
        collection="BradburyWB/he_leadeth_me",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: He Leadeth Me (hymntune), W. B. Bradbury",
    ),
    MutopiaAllowlistEntry(
        entry_id="woodworth",
        title="Woodworth (hymntune)",
        composer="W. B. Bradbury",
        midi_url="https://www.mutopiaproject.org/ftp/BradburyWB/woodworth/woodworth.mid",
        collection="BradburyWB/woodworth",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Woodworth (hymntune), W. B. Bradbury",
    ),
    MutopiaAllowlistEntry(
        entry_id="st-anne",
        title="St. Anne (hymntune)",
        composer="W. Croft",
        midi_url="https://www.mutopiaproject.org/ftp/CroftW/st_anne/st_anne.mid",
        collection="CroftW/st_anne",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: St. Anne (hymntune), W. Croft",
    ),
    MutopiaAllowlistEntry(
        entry_id="jesus-meine-zuversicht",
        title="Jesus, meine Zuversicht (hymntune)",
        composer="J. Cruger",
        midi_url="https://www.mutopiaproject.org/ftp/CrugerJ/Jesus_meine_zuversicht/Jesus_meine_zuversicht.mid",
        collection="CrugerJ/Jesus_meine_zuversicht",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Jesus, meine Zuversicht (hymntune), J. Cruger",
    ),
    MutopiaAllowlistEntry(
        entry_id="agape",
        title="Agape (hymntune)",
        composer="C. J. Dickinson",
        midi_url="https://www.mutopiaproject.org/ftp/DickinsonCJ/agape/agape.mid",
        collection="DickinsonCJ/agape",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Agape (hymntune), C. J. Dickinson",
    ),
    MutopiaAllowlistEntry(
        entry_id="near-the-cross",
        title="Near the Cross",
        composer="W. H. Doane",
        midi_url="https://www.mutopiaproject.org/ftp/DoaneWH/NearTheCross/NearTheCross.mid",
        collection="DoaneWH/NearTheCross",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Near the Cross, W. H. Doane",
    ),
    MutopiaAllowlistEntry(
        entry_id="to-god-be-the-glory",
        title="To God be the Glory",
        composer="W. H. Doane",
        midi_url="https://www.mutopiaproject.org/ftp/DoaneWH/ToGodBeTheGlory/ToGodBeTheGlory.mid",
        collection="DoaneWH/ToGodBeTheGlory",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: To God be the Glory, W. H. Doane",
    ),
    MutopiaAllowlistEntry(
        entry_id="i-am-thine",
        title="I Am Thine (hymntune)",
        composer="W. H. Doane",
        midi_url="https://www.mutopiaproject.org/ftp/DoaneWH/i_am_Thine_o_Lord/i_am_Thine_o_Lord.mid",
        collection="DoaneWH/i_am_Thine_o_Lord",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: I Am Thine (hymntune), W. H. Doane",
    ),
    MutopiaAllowlistEntry(
        entry_id="more-love-to-thee",
        title="More Love to Thee (hymntune)",
        composer="W. H. Doane",
        midi_url="https://www.mutopiaproject.org/ftp/DoaneWH/more_love_to_Thee_o_Christ/more_love_to_Thee_o_Christ.mid",
        collection="DoaneWH/more_love_to_Thee_o_Christ",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: More Love to Thee (hymntune), W. H. Doane",
    ),
    MutopiaAllowlistEntry(
        entry_id="melita",
        title="Melita (hymntune)",
        composer="J. B. Dykes",
        midi_url="https://www.mutopiaproject.org/ftp/DykesJB/melita/melita.mid",
        collection="DykesJB/melita",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Melita (hymntune), J. B. Dykes",
    ),
    MutopiaAllowlistEntry(
        entry_id="nicaea",
        title="Nicaea (hymntune)",
        composer="J. B. Dykes",
        midi_url="https://www.mutopiaproject.org/ftp/DykesJB/nicaea/nicaea.mid",
        collection="DykesJB/nicaea",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Nicaea (hymntune), J. B. Dykes",
    ),
    MutopiaAllowlistEntry(
        entry_id="diadem",
        title="Diadem",
        composer="J. Ellor",
        midi_url="https://www.mutopiaproject.org/ftp/EllorJ/diadem/diadem.mid",
        collection="EllorJ/diadem",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Diadem, J. Ellor",
    ),
    MutopiaAllowlistEntry(
        entry_id="diademata",
        title="Diademata",
        composer="G. J. Elvey",
        midi_url="https://www.mutopiaproject.org/ftp/ElveyGJ/diademata/diademata.mid",
        collection="ElveyGJ/diademata",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Diademata, G. J. Elvey",
    ),
    MutopiaAllowlistEntry(
        entry_id="trust-and-obey",
        title="Trust and Obey",
        composer="D. B. Towner",
        midi_url="https://www.mutopiaproject.org/ftp/TownerDB/trust_and_obey/trust_and_obey.mid",
        collection="TownerDB/trust_and_obey",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Trust and Obey, D. B. Towner",
    ),
    MutopiaAllowlistEntry(
        entry_id="carcassi-etude-3",
        title="Etude 3",
        composer="M. Carcassi",
        midi_url="https://www.mutopiaproject.org/ftp/CarcassiM/O60/carcassi-op60-03/carcassi-op60-03.mid",
        collection="CarcassiM/O60/carcassi-op60-03",
        license=MUTOPIA_PUBLIC_DOMAIN_SUMMARY,
        attribution="Mutopia Project: Etude 3, M. Carcassi",
    ),
    MutopiaAllowlistEntry(
        entry_id="sor-op35-no3",
        title="Op. 35, Study No. 3",
        composer="F. Sor",
        midi_url="https://www.mutopiaproject.org/ftp/SorF/O35/sorf_op35_no3/sorf_op35_no3.mid",
        collection="SorF/O35/sorf_op35_no3",
        license="Creative Commons Attribution-ShareAlike 3.0 via Mutopia Project",
        attribution="Mutopia Project: Op. 35, Study No. 3, F. Sor",
    ),
    MutopiaAllowlistEntry(
        entry_id="giuliani-op100-no10",
        title="24 Studies for the Guitar, No. 10",
        composer="M. Giuliani",
        midi_url="https://www.mutopiaproject.org/ftp/GiulianiM/O100/GiulianiOp100No10/GiulianiOp100No10.mid",
        collection="GiulianiM/O100/GiulianiOp100No10",
        license="Creative Commons Attribution-ShareAlike 4.0 via Mutopia Project",
        attribution="Mutopia Project: 24 Studies for the Guitar, No. 10, M. Giuliani",
    ),
    MutopiaAllowlistEntry(
        entry_id="spanish-romance",
        title="Spanish Romance",
        composer="Anonymous",
        midi_url="https://www.mutopiaproject.org/ftp/Anonymous/spanish-romance/spanish-romance.mid",
        collection="Anonymous/spanish-romance",
        license="Creative Commons Attribution-ShareAlike 2.5 via Mutopia Project",
        attribution="Mutopia Project: Spanish Romance, Anonymous",
    ),
)


def mutopia_allowlist_to_dict() -> dict[str, object]:
    return {"source": MUTOPIA_NETWORK_SOURCE.to_dict(), "entries": [entry.to_dict() for entry in MUTOPIA_ALLOWLIST]}


def get_mutopia_allowlist_entry(entry_id: str) -> MutopiaAllowlistEntry:
    for entry in MUTOPIA_ALLOWLIST:
        if entry.entry_id == entry_id:
            return entry
    raise ValueError(f"unknown Mutopia allowlist entry: {entry_id}")


def ingest_mutopia_allowlist_entry(
    entry_id: str,
    *,
    adapter: RemoteMelodyAdapter | None = None,
) -> tuple[Melody, ...]:
    entry = get_mutopia_allowlist_entry(entry_id)
    adapter = adapter or RemoteMelodyAdapter()
    melodies = adapter.load_from_url(entry.midi_url)
    return tuple(_attach_mutopia_metadata(melody, entry) for melody in melodies)


def ingest_mutopia_allowlist(
    entry_ids: tuple[str, ...] | None = None,
    *,
    adapter: RemoteMelodyAdapter | None = None,
) -> tuple[Melody, ...]:
    selected_ids = entry_ids or tuple(entry.entry_id for entry in MUTOPIA_ALLOWLIST)
    melodies: list[Melody] = []
    for entry_id in selected_ids:
        melodies.extend(ingest_mutopia_allowlist_entry(entry_id, adapter=adapter))
    return tuple(melodies)


def _attach_mutopia_metadata(melody: Melody, entry: MutopiaAllowlistEntry) -> Melody:
    source_path = melody.metadata.get("source_path") or melody.metadata.get("path")
    return attach_source_metadata(
        Melody.from_notes(
            melody_id=f"mutopia:{entry.entry_id}:{Path(melody.melody_id).name}",
            title=entry.title or melody.title,
            notes=melody.notes,
            composer=entry.composer or melody.composer,
            source="mutopia",
            metadata=dict(melody.metadata),
        ),
        SourceMetadata(
            source_type="network",
            source_name=MUTOPIA_NETWORK_SOURCE.name,
            source_path=str(source_path) if source_path else None,
            source_url=entry.midi_url,
            collection=entry.collection,
            license=entry.license,
            attribution=entry.attribution,
            composer=entry.composer,
            work_title=entry.title,
            rights_status="open",
        ),
    )
