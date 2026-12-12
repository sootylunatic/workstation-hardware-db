"""Record schema for hardware products stored as YAML (data-as-code).

Conventions
-----------
* Unknown is ``None`` (YAML ``null``) — never 0 and never ``false``.
* Numbers carry their unit in the field name (``_mm``, ``_gib``, ``_mts``, ``_w``).
* Canonical values live in the record; *evidence* lives in ``claims``. A claim
  points at a field path (see :mod:`hwdb.paths`) and states which value a
  source supports. The effective verification status of a field is computed
  from its claims (:mod:`hwdb.resolve`), never typed in by hand.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ID_RE = r"^[a-z0-9][a-z0-9\-]*$"
LABEL_RE = re.compile(r"^[A-Za-z0-9_\-#/+ ]+$")  # no dots: dots separate path segments
STORAGE_LABEL_RE = re.compile(r"^[A-Za-z0-9_\-#/+~. ]+$")  # printed names like "M.2-M1", "I-SATA0~I-SATA7"
OPTION_LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-#/+ ]*$")  # option keys; the printed name goes in 'name'

LaneCount = Literal[1, 2, 4, 8, 16]
PcieGen = Literal[1, 2, 3, 4, 5, 6]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Category(StrEnum):
    workstation = "workstation"
    motherboard = "motherboard"
    server = "server"
    barebone = "barebone"
    # category = what the vendor built it for (product line); the physical form is chassis_type / form_factor
    # (a rack workstation stays a workstation, a tower server stays a server)
    office_pc = "office_pc"  # business desktops: ThinkCentre, Lenovo V, OptiPlex, ProDesk / EliteDesk, Esprimo
    consumer_pc = "consumer_pc"  # home / gaming desktops: IdeaCentre, LOQ, Legion
    edge_pc = "edge_pc"  # fanless industrial / edge PCs with client CPUs and no BMC (ThinkEdge SE10/30/50/70)


class Lifecycle(StrEnum):
    active = "active"
    discontinued = "discontinued"
    unknown = "unknown"


class UpstreamType(StrEnum):
    direct_cpu = "direct_cpu"
    switch = "switch"
    chipset = "chipset"
    unknown = "unknown"


class ConnectorType(StrEnum):
    cem = "cem"  # standard PCIe card-edge slot on the board
    riser = "riser"  # slot that only exists on an (optional/OEM) riser card
    mcio = "mcio"
    slimsas = "slimsas"
    oculink = "oculink"
    ocp = "ocp"
    other = "other"


class ClaimStatus(StrEnum):
    unknown = "unknown"
    unverified = "unverified"
    source_supported = "source_supported"
    conflicting = "conflicting"
    human_verified = "human_verified"
    rejected = "rejected"


VERIFIED_STATUSES = frozenset({ClaimStatus.source_supported, ClaimStatus.human_verified})


class Alias(_Model):
    alias: str
    type: Literal["oem_part_number", "marketing_name", "fru", "retail_sku", "other"] = "other"
    locale: str | None = None


class Source(_Model):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_\-]*$")
    url: str
    title: str | None = None
    source_type: Literal[
        "manual", "datasheet", "quickspecs", "psref", "technical_guide", "product_page",
        "block_diagram", "bios_notes", "secondary", "other",
    ]
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    fetched_at: str | None = None  # ISO 8601 UTC
    access_notes: str | None = None


class Claim(_Model):
    field: str
    value: Any
    status: ClaimStatus
    source: str | None = None
    page: int | None = Field(default=None, ge=1)  # physical PDF page, 1-based
    printed_page: str | None = None
    section: str | None = None
    quote: str | None = None
    method: Literal["manual", "parser", "llm"] = "manual"
    reviewed_by: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _check(self) -> "Claim":
        if self.status == ClaimStatus.source_supported and not (self.source and self.quote and self.page):
            raise ValueError(f"{self.field}: source_supported needs 'source', 'quote' and physical 'page'")
        if self.status == ClaimStatus.human_verified:
            if self.method == "llm":
                raise ValueError(f"{self.field}: an LLM claim can never be human_verified")
            if not self.reviewed_by:
                raise ValueError(f"{self.field}: human_verified needs 'reviewed_by'")
        return self


# memory module types (config/memory_modules.yaml: class + ECC meaning, official sources). "soldered" = memory
# on the board (no module); CUDIMM/CSODIMM = DDR5 client modules with a clock driver; CAMM2/LPCAMM2 = JEDEC CAMM2
ModuleType = Literal["UDIMM", "RDIMM", "LRDIMM", "3DS-RDIMM", "3DS-LRDIMM", "MRDIMM", "SODIMM", "NVDIMM",
                     "CUDIMM", "CSODIMM", "CAMM2", "LPCAMM2", "soldered"]


class MemoryConfig(_Model):
    """Maximum capacity/speed for one documented build (CPU family, module type, DPC)."""

    label: str
    condition: str | None = None  # e.g. "EPYC 7002 (Rome) CPU", "2 DIMMs per channel"
    module_types: list[ModuleType] = []
    max_capacity_gib: int | None = Field(default=None, ge=1)
    max_mts: int | None = Field(default=None, ge=1)
    vendor_status: Literal["supported", "pending_validation", "unknown"] = "unknown"
    requirements: list[str] = []  # e.g. "NVDIMM jumper option"
    notes: str | None = None

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        if not LABEL_RE.match(v):
            raise ValueError(f"invalid memory config label {v!r}")
        return v


class Memory(_Model):
    type: Literal["DDR3", "DDR4", "DDR5", "LPDDR3", "LPDDR4", "LPDDR4X", "LPDDR5", "LPDDR5X"] | None = None
    supported_module_types: list[ModuleType] = []
    ecc: bool | None = None
    channels_per_cpu: int | None = Field(default=None, ge=1)
    max_active_channels_total: int | None = Field(default=None, ge=1)
    dimm_slots: int | None = Field(default=None, ge=1)  # total on the board / system
    max_capacity_gib: int | None = Field(default=None, ge=1)
    max_module_gib: int | None = Field(default=None, ge=1)  # largest single DIMM the vendor states
    max_mts: int | None = Field(default=None, ge=1)
    condition: str | None = None  # e.g. "with 2nd CPU installed"
    configs: list[MemoryConfig] = []
    speeds_mts: list[int] = []  # every speed the vendor lists (factory memory / per-CPU), ascending
    module_sizes_gib: list[int] = []  # module sizes offered by the vendor
    bandwidth_gbs: float | None = Field(default=None, gt=0)  # only when the document states it
    notes: str | None = None


class StorageKind(StrEnum):
    m2 = "m2"
    u2 = "u2"
    sata = "sata"
    sas = "sas"
    oculink = "oculink"
    slimsas = "slimsas"
    mcio = "mcio"
    mini_sas_hd = "mini_sas_hd"
    drive_bay = "drive_bay"  # chassis drive bays (servers): count + size in form_factors ("2.5-inch") + interfaces
    other = "other"


class StorageInterface(_Model):
    """A storage connector (or group of identical ones) on the board, or (kind drive_bay, owner decision
    2026-12-06) a group of chassis drive bays of one size: count, form_factors ["2.5-inch"], protocols."""

    label: str  # as printed in the manual, e.g. "M2_1", "M.2-M1", "SATA_4_7"
    kind: StorageKind
    # ports/devices behind this label (e.g. 4 SATA via one connector); null = the source does not state it
    count: int | None = Field(default=1, ge=1)
    protocols: list[Literal["pcie", "sata", "sas"]] = []
    pcie_generation: PcieGen | None = None
    pcie_lanes: LaneCount | None = None
    form_factors: list[str] = []  # e.g. ["2280", "22110"]
    controller: str | None = None  # e.g. "SoC", "LSI SAS3008"
    notes: str | None = None

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        if not STORAGE_LABEL_RE.match(v):
            raise ValueError(f"invalid storage label {v!r}")
        return v


class TopologyStorage(_Model):
    """Storage interface state in one topology (omitted interfaces = state not documented)."""

    interface: str
    enabled: bool = True
    pcie_lanes: LaneCount | None = None


class Slot(_Model):
    label: str
    connector_type: ConnectorType = ConnectorType.cem
    physical_width: LaneCount | None = None
    generation: PcieGen | None = None
    electrical_lanes_max: LaneCount | None = None
    upstream_type: UpstreamType = UpstreamType.unknown
    cpu_index: int | None = Field(default=None, ge=0)
    riser_required: bool | None = None
    riser_part_no: str | None = None
    gpu_usable: bool | None = None  # explicit 'false' excludes the slot from GPU search
    power_w: int | None = Field(default=None, ge=1)  # slot power as documented (e.g. 75W)
    max_card_width: Literal[1, 2, 3] | None = None  # card thickness in slots the position takes (double-width = 2)
    card_length: Literal["full", "half"] | None = None
    # documented splits of the slot ("x4/x4/x4/x4"); ["none"] = documented as not supported, [] = not known
    bifurcation: list[Literal["x8/x8", "x8/x4/x4", "x4/x4/x8", "x4/x4/x4/x4", "x4/x4", "x2/x2/x2/x2", "x2/x2",
                              "none"]] = []
    notes: str | None = None

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        if not LABEL_RE.match(v):
            raise ValueError(f"invalid slot label {v!r} (no dots, plain characters only)")
        return v


class Uplink(_Model):
    id: str = Field(pattern=r"^[A-Za-z0-9_\-]+$")
    link_type: UpstreamType
    generation: PcieGen | None = None
    lanes: LaneCount | None = None
    parent: str | None = None
    notes: str | None = None


class TopologySlot(_Model):
    """A slot's state inside one concurrently-usable configuration.

    ``lanes`` / ``generation``: ``"max"`` (default) = the slot's own maximum,
    a number = documented value in this topology, ``null`` = unknown here.
    Explicit values (not field presence) so JSON export/import is lossless.
    """

    slot: str
    enabled: bool = True
    lanes: LaneCount | Literal["max"] | None = "max"
    generation: PcieGen | Literal["max"] | None = "max"
    uplink: str | None = None

    def inherits(self, field: str) -> bool:
        return getattr(self, field) == "max"


class Requirements(_Model):
    """Things the buyer must add or set. Any entry makes a topology *conditional*."""

    cpu_count: int | None = Field(default=None, ge=1)
    risers: list[str] = []
    bios: list[str] = []
    other: list[str] = []

    def as_list(self) -> list[str]:
        out: list[str] = []
        if self.cpu_count and self.cpu_count > 1:
            out.append(f"{self.cpu_count} CPU")
        out += [f"riser: {r}" for r in self.risers]
        out += [f"BIOS: {b}" for b in self.bios]
        out += list(self.other)
        return out


class Topology(_Model):
    name: str
    requirements: Requirements = Requirements()
    tradeoffs: list[str] = []  # informational, e.g. "M.2_2 disabled" — does not make it conditional
    uplinks: list[Uplink] = []
    slots: list[TopologySlot]
    storage: list[TopologyStorage] = []
    notes: str | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not LABEL_RE.match(v):
            raise ValueError(f"invalid topology name {v!r}")
        return v


class _Option(_Model):
    """One factory option (CPU model, GPU, PSU, NIC ...). ``label`` is the key used in claim paths
    (no dots), ``name`` is the printed name."""

    label: str
    name: str
    notes: str | None = None

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        if not OPTION_LABEL_RE.match(v):
            raise ValueError(f"invalid option label {v!r} (no dots)")
        return v


class CpuOption(_Option):
    cores: int | None = Field(default=None, ge=1)
    threads: int | None = Field(default=None, ge=1)
    tdp_w: int | None = Field(default=None, ge=1)


class GpuOption(_Option):
    kind: Literal["integrated", "discrete"] | None = None
    memory_gib: int | None = Field(default=None, ge=1)
    memory_type: str | None = None
    power_w: int | None = Field(default=None, ge=1)
    slot_width: Literal[1, 2, 3, 4] | None = None
    ai_tops: int | None = Field(default=None, ge=1)
    # integrated graphics (owner request 2026-12-06): one model often has several, depending on the CPU
    cpu: str | None = None  # processors that bring it, as documented ("Core i5-13500T")
    execution_units: int | None = Field(default=None, ge=1)  # Intel EU / Xe vector engines, AMD compute units
    shaders: int | None = Field(default=None, ge=1)
    max_clock_ghz: float | None = Field(default=None, gt=0, le=10)
    architecture: str | None = None  # "Xe-LP / Gen 12.2", "RDNA 3"


class PsuOption(_Option):
    watts: int | None = Field(default=None, ge=1)
    efficiency_pct: int | None = Field(default=None, ge=50, le=100)
    rating: str | None = None  # "80 PLUS Platinum"
    kind: Literal["internal", "external", "hot_swap"] | None = None
    redundant: bool | None = None


class NetOption(_Option):
    kind: Literal["onboard", "optional", "ocp", "wlan", "bmc"] | None = None
    speed_gbps: float | None = Field(default=None, gt=0)
    ports: int | None = Field(default=None, ge=1)
    controller: str | None = None


class Feature(_Option):
    """Free-form documented item: management, RAID, bay, special hardware."""

    kind: str | None = None
    count: int | None = Field(default=None, ge=1)


class PortOption(_Option):
    """Connector group: what, how many, where. ``usb`` = the document does not name the connector shape; ``rj45`` / ``sfp``
    = the sockets on the case (the network controller belongs to ``network``)."""

    kind: Literal["usb_a", "usb_c", "usb", "thunderbolt", "hdmi", "displayport", "mini_displayport", "vga", "dvi", "rj45",
                  "sfp", "serial", "parallel", "ps2", "audio", "power", "other"] | None = None
    count: int | None = Field(default=None, ge=1)
    standard: str | None = None  # "USB 3.2 Gen 2", "HDMI 2.1 TMDS", "Thunderbolt 4"
    speed_gbps: float | None = Field(default=None, gt=0)
    location: Literal["front", "rear", "side", "internal"] | None = None


class Npu(_Model):
    name: str | None = None
    tops: int | None = Field(default=None, ge=1)


class GpuConstraints(_Model):
    max_gpu_count: int | None = None
    max_gpu_length_mm: int | None = None
    max_slot_width: int | None = None
    supported_gpu_power_w: int | None = None
    auxiliary_connectors: str | None = None
    factory_configurable: bool | None = None  # discrete GPU offered from the factory
    notes: str | None = None


class Power(_Model):
    psu_watts: list[int] = []
    max_psu_w: int | None = Field(default=None, ge=1)  # largest documented PSU option
    psu_type: str | None = None
    connectors: str | None = None
    gpu_power_budget_w: int | None = None
    builtin: bool | None = None  # False: external power adapter (Tiny / mini PCs)
    notes: str | None = None


class CpuSupport(_Model):
    """A CPU family the board/system supports, and the PCIe generation it brings.

    The board's slot generation can be capped by an older CPU family (e.g. a Gen4
    SP3 board with an EPYC 7001 runs Gen3). ``pcie_gen`` is the family's own value.
    """

    family: str
    pcie_gen: PcieGen | None = None
    min_bios: str | None = None
    max_bios: str | None = None
    latest_bios_supported: bool | None = None  # False: support dropped in the latest BIOS
    notes: str | None = None

    @field_validator("family")
    @classmethod
    def _family(cls, v: str) -> str:
        if not LABEL_RE.match(v):
            raise ValueError(f"invalid CPU family name {v!r} (no dots)")
        return v


class Variant(_Model):
    id: str = Field(pattern=ID_RE)
    revision: str | None = None
    oem_part_number: str | None = None
    oem_brand: str | None = None
    form_factor: str | None = None
    chassis_type: Literal["tower", "rack", "desktop", "sff", "mini", "none"] | None = None
    dimensions_mm: str | None = None
    weight_kg: float | None = Field(default=None, gt=0)
    socket: str | None = None
    cpu_socket_count: int | None = Field(default=None, ge=1)
    chipset: str | None = None
    cpu_support: list[CpuSupport] = []
    memory: Memory = Memory()
    slots: list[Slot] = []
    storage: list[StorageInterface] = []
    topologies: list[Topology] = []
    gpu: GpuConstraints = GpuConstraints()
    power: Power = Power()
    npu: Npu = Npu()
    tpm: str | None = None
    # factory options and documented features (claims: <list>.<LABEL> presence, <list>.<LABEL>.<field>)
    cpu_options: list[CpuOption] = []
    gpu_options: list[GpuOption] = []
    psu_options: list[PsuOption] = []
    network: list[NetOption] = []
    management: list[Feature] = []
    raid: list[Feature] = []
    bays: list[Feature] = []
    other_hardware: list[Feature] = []
    ports: list[PortOption] = []
    aliases: list[Alias] = []
    claims: list[Claim] = []
    # explicit human decisions for fields without a value (owner decision 2026-12-06, admin editor):
    # "none" = officially has none (e.g. no NPU), "not_stated" = the vendor does not state it,
    # "unknown" = not decided yet. Keys are field paths ("npu", "memory.channels_per_cpu", "slots").
    field_states: dict[str, Literal["none", "not_stated", "unknown"]] = {}
    notes: str | None = None

    @model_validator(mode="after")
    def _unique_option_labels(self) -> "Variant":
        for name in OPTION_LISTS:
            labels = [o.label for o in getattr(self, name)]
            if len(labels) != len(set(labels)):
                raise ValueError(f"{name}: duplicate labels {sorted({x for x in labels if labels.count(x) > 1})}")
        return self

    @model_validator(mode="before")
    @classmethod
    def _merge_extra_claims(cls, data):
        """`extra_claims` lets a YAML variant reuse an anchored base claim list and add its own."""
        if isinstance(data, dict) and "extra_claims" in data:
            data = dict(data)
            data["claims"] = list(data.get("claims") or []) + list(data.pop("extra_claims") or [])
        return data


OPTION_LISTS = ("cpu_options", "gpu_options", "psu_options", "network", "management", "raid", "bays", "other_hardware",
                "ports")


class FactoryConfig(_Model):
    """A preconfigured model / SKU as the vendor sells it. Not a separate search row: listed in the
    model's detail panel and findable by part number."""

    part_number: str
    variant: str | None = None  # variant id when the model has several
    name: str | None = None
    cpu: str | None = None
    memory: str | None = None
    storage: str | None = None
    gpu: str | None = None
    psu: str | None = None
    os: str | None = None
    region: str | None = None
    source: str | None = None
    page: int | None = Field(default=None, ge=1)
    quote: str | None = None


class Product(_Model):
    schema_version: Literal[1] = 1
    id: str = Field(pattern=ID_RE)
    synthetic: bool = False  # test fixtures only; rejected by the live-data loader
    manufacturer: str = Field(pattern=ID_RE)
    canonical_model: str
    category: Category
    family: str | None = None
    release_year: int | None = Field(default=None, ge=1990, le=2100)
    lifecycle_status: Lifecycle = Lifecycle.unknown
    official_url: str | None = None
    aliases: list[Alias] = []
    sources: list[Source] = []
    variants: list[Variant] = Field(min_length=1)
    configurations: list[FactoryConfig] = []
    stale: str | None = None  # set when the source document changed and could not be re-extracted
    # set (ISO 8601 UTC) when a human approved the whole record in the admin editor (every field decided);
    # the VPS pipeline no longer rebuilds an approved model's draft
    approved_at: str | None = None
    notes: str | None = None
