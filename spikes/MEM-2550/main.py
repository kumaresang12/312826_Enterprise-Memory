import io
import ipaddress
import json
import os
import re
import string
import time
import uuid
from email.utils import parseaddr
from hashlib import sha256
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import pandas as pd
import requests


@dataclass
class GuardrailsConfig:
    analyzer_url: str
    anonymizer_url: str
    default_language: str = "en"
    block_mode: bool = True
    flow_name: str = "mem_2550_spike"
    critical_entities: set[str] = field(
        default_factory=lambda: {"US_SSN", "SSN", "CREDIT_CARD", "PASSPORT"}
    )
    entity_actions: dict[str, str] = field(default_factory=dict)


@dataclass
class RuntimeContext:
    encrypted_tokens: dict[str, str] = field(default_factory=dict)


@dataclass
class AuditEvent:
    timestamp: str
    flow_name: str
    direction: str
    entity_type: str
    score: float
    action_taken: str
    start: int
    end: int


@dataclass
class IncidentEvent:
    timestamp: str
    flow_name: str
    direction: str
    entity_type: str
    message: str


class GuardrailsBlockedError(Exception):
    def __init__(self, entity_type: str):
        self.entity_type = entity_type
        super().__init__(f"Blocked by guardrails for critical entity: {entity_type}")


class PresidioGuardrails:
    PRESET_ENTITIES = [
        "CREDIT_CARD",
        "CRYPTO",
        "DATE_TIME",
        "EMAIL_ADDRESS",
        "IBAN_CODE",
        "IP_ADDRESS",
        "MAC_ADDRESS",
        "LOCATION",
        "PERSON",
        "PHONE_NUMBER",
        "MEDICAL_LICENSE",
        "URL",
    ]

    CUSTOM_PATTERNS: dict[str, list[re.Pattern[str]]] = {
        "EMPLOYEE_ID": [re.compile(r"\bEMP-\d{4,8}\b")],
        "CONTRACT_NUMBER": [re.compile(r"\bCN-\d{5,10}\b")],
        "PROPRIETARY_CODE": [re.compile(r"\bPRC-[A-Z0-9]{6,12}\b")],
        "PASSPORT": [re.compile(r"\bP\d{7,8}\b")],
        "CREDIT_CARD": [re.compile(r"\b(?:\d[ -]?){12,19}\b")],
        "CRYPTO": [
            re.compile(r"\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b"),
            re.compile(r"\bbc1[ac-hj-np-z02-9]{11,71}\b", re.IGNORECASE),
        ],
        "DATE_TIME": [
            re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?\b"),
            re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"),
            re.compile(r"\b\d{1,2}:\d{2}(?:\s?[APMapm]{2})?\b"),
        ],
        "EMAIL_ADDRESS": [
            re.compile(r"\b[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b")
        ],
        "IBAN_CODE": [re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b")],
        "IP_ADDRESS": [
            re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
            re.compile(r"\b(?:[0-9A-Fa-f]{1,4}:){2,7}[0-9A-Fa-f]{1,4}\b"),
        ],
        "MAC_ADDRESS": [
            re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b"),
            re.compile(r"\b(?:[0-9A-Fa-f]{2}-){5}[0-9A-Fa-f]{2}\b"),
        ],
        "NRP": [
            re.compile(
                r"\b(american|indian|canadian|british|christian|muslim|hindu|jewish|buddhist|democrat|republican|liberal|conservative)\b",
                re.IGNORECASE,
            )
        ],
        "LOCATION": [
            re.compile(r"\b(?:in|at|from|near|located in)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\b"),
            re.compile(r"\b(Seattle|London|Delhi|Singapore|Sydney|Lagos|Bangkok|Helsinki|Seoul|Warsaw|Rome|Madrid)\b"),
        ],
        "PERSON": [
            re.compile(r"\b(?:name is|I am|Mr\.|Mrs\.|Ms\.|Dr\.)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b")
        ],
        "PHONE_NUMBER": [
            re.compile(r"\b(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?)\d{3,4}[\s-]?\d{3,4}\b")
        ],
        "MEDICAL_LICENSE": [
            re.compile(r"\b(?:MD|RN|NP|PA)-\d{5,10}\b", re.IGNORECASE),
            re.compile(r"\b\d{7,10}\b"),
        ],
        "URL": [re.compile(r"\bhttps?://[^\s/$.?#].[^\s]*\b", re.IGNORECASE)],
        "US_BANK_NUMBER": [re.compile(r"\b\d{8,17}\b")],
        "US_DRIVER_LICENSE": [re.compile(r"\b[A-Z0-9]{5,20}\b")],
        "US_ITIN": [re.compile(r"\b9\d{2}[- ]?(7\d|8\d)[- ]?\d{4}\b")],
        "US_MBI": [re.compile(r"\b[1-9][A-HJ-NP-Z0-9]{10}\b")],
        "US_NPI": [re.compile(r"\b\d{10}\b")],
        "US_PASSPORT": [re.compile(r"\b\d{9}\b")],
        "US_SSN": [re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{9}\b")],
        "UK_NHS": [re.compile(r"\b\d{3}\s?\d{3}\s?\d{4}\b")],
        "UK_NINO": [re.compile(r"\b(?!BG|GB|KN|NK|NT|TN|ZZ)[A-CEGHJ-PR-TW-Z]{2}\d{6}[A-D]?\b")],
        "UK_PASSPORT": [re.compile(r"\b[A-Z]{2}\d{7}\b")],
        "UK_POSTCODE": [
            re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2})\b", re.IGNORECASE)
        ],
        "UK_VEHICLE_REGISTRATION": [
            re.compile(r"\b[A-Z]{2}\d{2}\s?[A-Z]{3}\b"),
            re.compile(r"\b[A-Z]\d{1,3}\s?[A-Z]{3}\b"),
            re.compile(r"\b[A-Z]{3}\s?\d{1,3}[A-Z]\b"),
        ],
        "ES_NIF": [re.compile(r"\b\d{8}[A-Z]\b")],
        "ES_NIE": [re.compile(r"\b[XYZ]\d{7}[A-Z]\b")],
        "IT_FISCAL_CODE": [re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b")],
        "IT_DRIVER_LICENSE": [re.compile(r"\b[A-Z]{1,2}\d{6,8}\b")],
        "IT_VAT_CODE": [re.compile(r"\b\d{11}\b")],
        "IT_PASSPORT": [re.compile(r"\b[A-Z0-9]{2}\d{7}\b")],
        "IT_IDENTITY_CARD": [re.compile(r"\b[A-Z]{2}\d{5}[A-Z]{2}\b")],
        "PL_PESEL": [re.compile(r"\b\d{11}\b")],
        "SG_NRIC_FIN": [re.compile(r"\b[STFG]\d{7}[A-Z]\b", re.IGNORECASE)],
        "SG_UEN": [re.compile(r"\b(?:\d{8}|\d{9}|\d{10})[A-Z]\b")],
        "AU_ABN": [re.compile(r"\b\d{11}\b")],
        "AU_ACN": [re.compile(r"\b\d{9}\b")],
        "AU_TFN": [re.compile(r"\b\d{8,9}\b")],
        "AU_MEDICARE": [re.compile(r"\b\d{10,11}\b")],
        "IN_PAN": [re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")],
        "IN_AADHAAR": [re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")],
        "IN_VEHICLE_REGISTRATION": [
            re.compile(r"\b[A-Z]{2}\d{1,2}[A-Z]{1,3}\d{1,4}\b", re.IGNORECASE)
        ],
        "IN_VOTER": [re.compile(r"\b[A-Z]{3}\d{7}\b")],
        "IN_PASSPORT": [re.compile(r"\b[A-Z]\d{7}\b")],
        "IN_GSTIN": [re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b")],
        "FI_PERSONAL_IDENTITY_CODE": [
            re.compile(r"\b\d{6}(?:\+|-|A)\d{3}[0-9A-Y]\b", re.IGNORECASE)
        ],
        "KR_DRIVER_LICENSE": [re.compile(r"\b\d{2}-\d{2}-\d{6}-\d{2}\b")],
        "KR_FRN": [re.compile(r"\b\d{6}-\d{7}\b")],
        "KR_PASSPORT": [re.compile(r"\b[MSROD]\d{8}\b", re.IGNORECASE)],
        "KR_BRN": [re.compile(r"\b\d{3}-\d{2}-\d{5}\b|\b\d{10}\b")],
        "KR_RRN": [re.compile(r"\b\d{6}-\d{7}\b")],
        "NG_NIN": [re.compile(r"\b\d{11}\b")],
        "NG_VEHICLE_REGISTRATION": [re.compile(r"\b[A-Z]{3}\s?\d{3}\s?[A-Z]{2}\b")],
        "TH_TNIN": [re.compile(r"\b\d{13}\b")],
    }

    CONTEXT_TERMS: dict[str, set[str]] = {
        "NRP": {"nationality", "religion", "political", "party", "group", "ethnicity"},
        "US_BANK_NUMBER": {"bank", "account", "routing", "ach"},
        "US_DRIVER_LICENSE": {"driver", "license", "dl"},
        "US_ITIN": {"itin", "taxpayer", "tax"},
        "US_MBI": {"medicare", "mbi"},
        "US_NPI": {"npi", "provider", "healthcare"},
        "US_PASSPORT": {"passport", "travel"},
        "US_SSN": {"ssn", "social", "security"},
        "UK_NHS": {"nhs", "health", "medical"},
        "UK_NINO": {"nino", "insurance", "tax"},
        "UK_PASSPORT": {"passport", "uk"},
        "UK_POSTCODE": {"postcode", "postal", "address", "uk"},
        "UK_VEHICLE_REGISTRATION": {"vehicle", "registration", "number plate", "vrm"},
        "ES_NIF": {"nif", "tax", "spain"},
        "ES_NIE": {"nie", "foreign", "spain"},
        "IT_FISCAL_CODE": {"fiscal", "codice", "italy"},
        "IT_DRIVER_LICENSE": {"driver", "license", "italy"},
        "IT_VAT_CODE": {"vat", "partita", "italy"},
        "IT_PASSPORT": {"passport", "italy"},
        "IT_IDENTITY_CARD": {"identity", "card", "italy"},
        "PL_PESEL": {"pesel", "poland"},
        "SG_NRIC_FIN": {"nric", "fin", "singapore"},
        "SG_UEN": {"uen", "singapore", "entity"},
        "AU_ABN": {"abn", "australia", "business"},
        "AU_ACN": {"acn", "australia", "company"},
        "AU_TFN": {"tfn", "australia", "tax"},
        "AU_MEDICARE": {"medicare", "australia"},
        "IN_PAN": {"pan", "india", "tax"},
        "IN_AADHAAR": {"aadhaar", "uid", "india"},
        "IN_VEHICLE_REGISTRATION": {"vehicle", "registration", "india", "rc"},
        "IN_VOTER": {"voter", "epic", "india"},
        "IN_PASSPORT": {"passport", "india"},
        "IN_GSTIN": {"gst", "gstin", "india"},
        "FI_PERSONAL_IDENTITY_CODE": {"henkil", "identity", "finland", "finnish", "id"},
        "KR_DRIVER_LICENSE": {"driver", "license", "korea"},
        "KR_FRN": {"foreigner", "registration", "korea"},
        "KR_PASSPORT": {"passport", "korea"},
        "KR_BRN": {"business", "registration", "korea"},
        "KR_RRN": {"resident", "registration", "korea"},
        "NG_NIN": {"nin", "national", "nigeria"},
        "NG_VEHICLE_REGISTRATION": {"vehicle", "plate", "nigeria"},
        "TH_TNIN": {"thai", "national", "id", "tnin"},
        "MEDICAL_LICENSE": {"license", "medical", "doctor", "nurse"},
        "LOCATION": {"in", "at", "from", "located", "city", "country", "address"},
        "PERSON": {"name", "mr", "mrs", "ms", "dr", "patient", "employee"},
        "PHONE_NUMBER": {"phone", "mobile", "contact", "call"},
        "URL": {"url", "website", "portal", "http", "https"},
        "CRYPTO": {"wallet", "bitcoin", "btc", "crypto", "address"},
        "DATE_TIME": {"date", "time", "meeting", "schedule", "at", "on"},
    }

    def __init__(self, config: GuardrailsConfig):
        self.config = config
        self.audit_events: list[AuditEvent] = []
        self.incidents: list[IncidentEvent] = []

    def wait_for_services(self, timeout_seconds: int = 120) -> None:
        start = time.time()
        analyzer_ok = False
        anonymizer_ok = False

        while time.time() - start < timeout_seconds:
            analyzer_ok = self._check_analyzer()
            anonymizer_ok = self._check_anonymizer()
            if analyzer_ok and anonymizer_ok:
                return
            time.sleep(2)

        raise RuntimeError(
            f"Presidio services did not become ready in {timeout_seconds}s "
            f"(analyzer_ready={analyzer_ok}, anonymizer_ready={anonymizer_ok})"
        )

    def _check_analyzer(self) -> bool:
        try:
            response = requests.post(
                f"{self.config.analyzer_url}/analyze",
                json={"text": "hello", "language": self.config.default_language},
                timeout=5,
            )
            return response.status_code == 200
        except requests.RequestException:
            return False

    def _check_anonymizer(self) -> bool:
        try:
            response = requests.post(
                f"{self.config.anonymizer_url}/anonymize",
                json={"text": "hello", "analyzer_results": []},
                timeout=5,
            )
            return response.status_code == 200
        except requests.RequestException:
            return False

    def guard_text(
        self,
        text: str,
        direction: str,
        context: RuntimeContext,
        flow_name: str,
        language: str | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        if not text:
            return text, []

        lang = language or self.config.default_language
        detections = self._detect_entities(text, lang)
        detections_sorted = sorted(detections, key=lambda item: item["start"], reverse=True)

        transformed_text = text
        applied = []

        for detection in detections_sorted:
            if detection["start"] < 0 or detection["end"] > len(transformed_text) or detection["start"] >= detection["end"]:
                print(
                    f"[SKIP] flow={flow_name} direction={direction} "
                    f"entity={detection.get('entity_type', '-') } "
                    f"reason=out_of_bounds span=({detection.get('start')},{detection.get('end')}) "
                    f"text_length={len(transformed_text)}"
                )
                continue

            entity_type = detection["entity_type"]
            action = self._resolve_action(entity_type)

            self._log_event(
                flow_name=flow_name,
                direction=direction,
                entity_type=entity_type,
                score=detection.get("score", 0.0),
                action_taken=action,
                start=detection["start"],
                end=detection["end"],
            )

            if action == "BLOCK" or (
                self.config.block_mode and entity_type in self.config.critical_entities
            ):
                self._log_incident(flow_name=flow_name, direction=direction, entity_type=entity_type)
                raise GuardrailsBlockedError(entity_type)

            transformed_text = self._apply_action(
                text=transformed_text,
                detection=detection,
                action=action,
                context=context,
            )
            applied.append({"entity_type": entity_type, "action": action})

        return transformed_text, applied

    def scan_json_payload(
        self,
        payload: Any,
        context: RuntimeContext,
        flow_name: str,
        language: str | None = None,
    ) -> Any:
        if isinstance(payload, dict):
            return {
                key: self.scan_json_payload(value, context, flow_name, language)
                for key, value in payload.items()
            }
        if isinstance(payload, list):
            return [self.scan_json_payload(item, context, flow_name, language) for item in payload]
        if isinstance(payload, str):
            try:
                sanitized, _ = self.guard_text(
                    text=payload,
                    direction="structured_input",
                    context=context,
                    flow_name=flow_name,
                    language=language,
                )
                return sanitized
            except GuardrailsBlockedError as blocked:
                blocked_value = f"<BLOCKED:{blocked.entity_type}>"
                print(
                    f"[STRUCTURED_BLOCK] flow={flow_name} type=json "
                    f"entity={blocked.entity_type} replacement={blocked_value}"
                )
                return blocked_value
        return payload

    def scan_csv_payload(
        self,
        csv_text: str,
        context: RuntimeContext,
        flow_name: str,
        language: str | None = None,
    ) -> str:
        df = pd.read_csv(
            io.StringIO(csv_text),
            dtype=str,
            keep_default_na=False,
            na_filter=False,
        )
        object_columns = df.select_dtypes(include=["object"]).columns

        def sanitize_csv_cell(value: Any, column_name: str) -> Any:
            if not isinstance(value, str):
                return value
            try:
                return self.guard_text(
                    text=value,
                    direction="structured_input",
                    context=context,
                    flow_name=flow_name,
                    language=language,
                )[0]
            except GuardrailsBlockedError as blocked:
                blocked_value = f"<BLOCKED:{blocked.entity_type}>"
                print(
                    f"[STRUCTURED_BLOCK] flow={flow_name} type=csv "
                    f"column={column_name} entity={blocked.entity_type} "
                    f"replacement={blocked_value}"
                )
                return blocked_value

        for col in object_columns:
            df[col] = df[col].apply(lambda value: sanitize_csv_cell(value, col))
        return df.to_csv(index=False)

    def _detect_entities(self, text: str, language: str) -> list[dict[str, Any]]:
        analyzer_results = self._analyze_with_presidio(text, language)
        custom_results = self._analyze_with_custom_recognizers(text)
        merged = analyzer_results + custom_results
        return self._dedupe_results(merged)

    def _analyze_with_presidio(self, text: str, language: str) -> list[dict[str, Any]]:
        payload = {
            "text": text,
            "language": language,
        }
        response = requests.post(
            f"{self.config.analyzer_url}/analyze",
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
        return [
            {
                "start": item["start"],
                "end": item["end"],
                "entity_type": item["entity_type"],
                "score": float(item.get("score", 0.0)),
            }
            for item in data
            if item.get("entity_type") in set(self.PRESET_ENTITIES)
        ]

    def _analyze_with_custom_recognizers(self, text: str) -> list[dict[str, Any]]:
        custom = []
        for entity_type, patterns in self.CUSTOM_PATTERNS.items():
            for pattern in patterns:
                for match in pattern.finditer(text):
                    candidate = match.group(0)
                    if not self._passes_context(entity_type, text, match.start(), match.end()):
                        continue
                    if not self._is_valid_candidate(entity_type, candidate):
                        continue
                    score = 0.92 if entity_type in self.CONTEXT_TERMS else 1.0
                    custom.append(
                        {
                            "start": match.start(),
                            "end": match.end(),
                            "entity_type": entity_type,
                            "score": score,
                        }
                    )
        return custom

    def _passes_context(self, entity_type: str, text: str, start: int, end: int) -> bool:
        terms = self.CONTEXT_TERMS.get(entity_type)
        if not terms:
            return True
        window_start = max(0, start - 40)
        window_end = min(len(text), end + 40)
        window = text[window_start:window_end].lower()
        return any(term in window for term in terms)

    def _is_valid_candidate(self, entity_type: str, candidate: str) -> bool:
        normalized = re.sub(r"\s+", "", candidate)
        digits_only = re.sub(r"\D", "", candidate)

        if entity_type == "CREDIT_CARD":
            return 12 <= len(digits_only) <= 19 and self._luhn_check(digits_only)
        if entity_type == "EMAIL_ADDRESS":
            return self._is_valid_email(candidate)
        if entity_type == "IBAN_CODE":
            return self._iban_mod97(candidate)
        if entity_type == "IP_ADDRESS":
            return self._is_valid_ip(candidate)
        if entity_type == "CRYPTO":
            return self._is_valid_btc_address(candidate)
        if entity_type == "URL":
            return self._is_valid_url(candidate)
        if entity_type == "US_NPI":
            return len(digits_only) == 10 and self._is_valid_us_npi(digits_only)
        if entity_type == "UK_NHS":
            return len(digits_only) == 10 and self._is_valid_uk_nhs(digits_only)
        if entity_type == "ES_NIF":
            return self._is_valid_es_nif(normalized)
        if entity_type == "ES_NIE":
            return self._is_valid_es_nie(normalized)
        if entity_type == "IT_VAT_CODE":
            return len(digits_only) == 11 and self._is_valid_it_vat(digits_only)
        if entity_type == "PL_PESEL":
            return len(digits_only) == 11 and self._is_valid_pl_pesel(digits_only)
        if entity_type == "SG_NRIC_FIN":
            return self._is_valid_sg_nric_fin(normalized.upper())
        if entity_type == "AU_ABN":
            return len(digits_only) == 11 and self._is_valid_au_abn(digits_only)
        if entity_type == "AU_ACN":
            return len(digits_only) == 9 and self._is_valid_au_acn(digits_only)
        if entity_type == "AU_TFN":
            return len(digits_only) in {8, 9} and self._is_valid_au_tfn(digits_only)
        if entity_type == "AU_MEDICARE":
            return bool(re.fullmatch(r"\d{10,11}", digits_only))
        if entity_type == "IN_AADHAAR":
            return len(digits_only) == 12 and self._is_valid_aadhaar(digits_only)
        if entity_type == "IN_GSTIN":
            return bool(
                re.fullmatch(
                    r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]",
                    normalized.upper(),
                )
            )
        if entity_type == "FI_PERSONAL_IDENTITY_CODE":
            return bool(re.fullmatch(r"\d{6}(?:\+|-|A)\d{3}[0-9A-Y]", normalized.upper()))
        if entity_type == "KR_BRN":
            return self._is_valid_kr_brn(digits_only)
        if entity_type == "KR_RRN":
            return self._is_valid_kr_rrn(digits_only)
        if entity_type == "TH_TNIN":
            return len(digits_only) == 13
        if entity_type == "MEDICAL_LICENSE":
            return len(digits_only) >= 5
        return True

    @staticmethod
    def _luhn_check(number: str) -> bool:
        total = 0
        reverse_digits = number[::-1]
        for index, digit_char in enumerate(reverse_digits):
            digit = int(digit_char)
            if index % 2 == 1:
                digit *= 2
                if digit > 9:
                    digit -= 9
            total += digit
        return total % 10 == 0

    @staticmethod
    def _is_valid_email(candidate: str) -> bool:
        parsed = parseaddr(candidate)[1]
        if parsed != candidate:
            return False
        if "@" not in candidate:
            return False
        local, domain = candidate.rsplit("@", 1)
        return bool(local) and "." in domain and not domain.startswith(".")

    @staticmethod
    def _iban_mod97(candidate: str) -> bool:
        iban = re.sub(r"\s+", "", candidate).upper()
        if len(iban) < 15 or len(iban) > 34:
            return False
        rearranged = iban[4:] + iban[:4]
        converted = ""
        for char in rearranged:
            if char.isdigit():
                converted += char
            elif char.isalpha():
                converted += str(ord(char) - 55)
            else:
                return False
        return int(converted) % 97 == 1

    @staticmethod
    def _is_valid_ip(candidate: str) -> bool:
        try:
            ipaddress.ip_address(candidate)
            return True
        except ValueError:
            return False

    @staticmethod
    def _is_valid_url(candidate: str) -> bool:
        parsed = urlparse(candidate)
        if parsed.scheme not in {"http", "https"}:
            return False
        host = parsed.netloc.split(":")[0]
        return bool(re.match(r"^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", host))

    @staticmethod
    def _is_valid_btc_address(candidate: str) -> bool:
        if candidate.lower().startswith("bc1"):
            return 14 <= len(candidate) <= 74
        alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
        if not all(char in alphabet for char in candidate):
            return False
        decoded = 0
        try:
            for char in candidate:
                decoded = decoded * 58 + alphabet.index(char)
            combined = decoded.to_bytes(25, byteorder="big", signed=False)
        except (OverflowError, ValueError):
            return False
        payload, checksum = combined[:-4], combined[-4:]
        return sha256(sha256(payload).digest()).digest()[:4] == checksum

    @staticmethod
    def _is_valid_us_npi(number: str) -> bool:
        return PresidioGuardrails._luhn_check("80840" + number)

    @staticmethod
    def _is_valid_uk_nhs(number: str) -> bool:
        weights = [10, 9, 8, 7, 6, 5, 4, 3, 2]
        total = sum(int(number[index]) * weights[index] for index in range(9))
        remainder = total % 11
        check_digit = 11 - remainder
        if check_digit == 11:
            check_digit = 0
        if check_digit == 10:
            return False
        return check_digit == int(number[9])

    @staticmethod
    def _is_valid_es_nif(candidate: str) -> bool:
        letters = "TRWAGMYFPDXBNJZSQVHLCKE"
        if not re.match(r"^\d{8}[A-Z]$", candidate):
            return False
        return letters[int(candidate[:8]) % 23] == candidate[-1]

    @staticmethod
    def _is_valid_es_nie(candidate: str) -> bool:
        mapping = {"X": "0", "Y": "1", "Z": "2"}
        if not re.match(r"^[XYZ]\d{7}[A-Z]$", candidate):
            return False
        nif = mapping[candidate[0]] + candidate[1:]
        return PresidioGuardrails._is_valid_es_nif(nif)

    @staticmethod
    def _is_valid_it_vat(number: str) -> bool:
        odd_sum = sum(int(number[index]) for index in range(0, 10, 2))
        even_sum = 0
        for index in range(1, 10, 2):
            doubled = int(number[index]) * 2
            even_sum += doubled - 9 if doubled > 9 else doubled
        checksum = (10 - ((odd_sum + even_sum) % 10)) % 10
        return checksum == int(number[10])

    @staticmethod
    def _is_valid_pl_pesel(number: str) -> bool:
        weights = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]
        checksum = (10 - (sum(int(number[index]) * weights[index] for index in range(10)) % 10)) % 10
        return checksum == int(number[10])

    @staticmethod
    def _is_valid_sg_nric_fin(number: str) -> bool:
        if not re.match(r"^[STFG]\d{7}[A-Z]$", number):
            return False
        weights = [2, 7, 6, 5, 4, 3, 2]
        offset = 4 if number[0] in {"T", "G"} else 0
        total = sum(int(number[index + 1]) * weights[index] for index in range(7)) + offset
        if number[0] in {"S", "T"}:
            mapping = "JZIHGFEDCBA"
        else:
            mapping = "XWUTRQPNMLK"
        return number[-1] == mapping[total % 11]

    @staticmethod
    def _is_valid_au_abn(number: str) -> bool:
        digits = [int(char) for char in number]
        digits[0] -= 1
        weights = [10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19]
        total = sum(digits[index] * weights[index] for index in range(11))
        return total % 89 == 0

    @staticmethod
    def _is_valid_au_acn(number: str) -> bool:
        weights = [8, 7, 6, 5, 4, 3, 2, 1]
        total = sum(int(number[index]) * weights[index] for index in range(8))
        check_digit = (10 - (total % 10)) % 10
        return check_digit == int(number[8])

    @staticmethod
    def _is_valid_au_tfn(number: str) -> bool:
        if len(number) == 8:
            weights = [10, 7, 8, 4, 6, 3, 5, 1]
        else:
            weights = [1, 4, 3, 7, 5, 8, 6, 9, 10]
        total = sum(int(number[index]) * weights[index] for index in range(len(number)))
        return total % 11 == 0

    @staticmethod
    def _is_valid_au_medicare(number: str) -> bool:
        base = re.sub(r"\D", "", number)[:10]
        if len(base) < 9:
            return False
        weights = [1, 3, 7, 9, 1, 3, 7, 9]
        total = sum(int(base[index]) * weights[index] for index in range(8))
        return total % 10 == int(base[8])

    @staticmethod
    def _verhoeff_checksum(number: str) -> int:
        d = [
            [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
            [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
            [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
            [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
            [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
            [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
            [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
            [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
            [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
            [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
        ]
        p = [
            [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
            [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
            [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
            [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
            [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
            [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
            [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
            [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
        ]
        c = 0
        reversed_digits = list(map(int, reversed(number)))
        for index, digit in enumerate(reversed_digits):
            c = d[c][p[index % 8][digit]]
        return c

    @staticmethod
    def _is_valid_aadhaar(number: str) -> bool:
        return PresidioGuardrails._verhoeff_checksum(number) == 0

    @staticmethod
    def _is_valid_gstin(number: str) -> bool:
        charset = string.digits + string.ascii_uppercase
        if len(number) != 15:
            return False
        factor = 2
        total = 0
        for char in reversed(number[:-1]):
            code_point = charset.find(char)
            if code_point == -1:
                return False
            addend = factor * code_point
            factor = 1 if factor == 2 else 2
            addend = (addend // len(charset)) + (addend % len(charset))
            total += addend
        check_code_point = (len(charset) - (total % len(charset))) % len(charset)
        return charset[check_code_point] == number[-1]

    @staticmethod
    def _is_valid_fi_henkilo(number: str) -> bool:
        if not re.match(r"^\d{6}(?:\+|-|A)\d{3}[0-9A-Y]$", number):
            return False
        control_chars = "0123456789ABCDEFHJKLMNPRSTUVWXY"
        base = number[:6] + number[7:10]
        return control_chars[int(base) % 31] == number[-1]

    @staticmethod
    def _is_valid_kr_brn(number: str) -> bool:
        if len(number) != 10:
            return False
        weights = [1, 3, 7, 1, 3, 7, 1, 3, 5]
        total = sum(int(number[index]) * weights[index] for index in range(9))
        total += (int(number[8]) * 5) // 10
        check_digit = (10 - (total % 10)) % 10
        return check_digit == int(number[9])

    @staticmethod
    def _is_valid_kr_rrn(number: str) -> bool:
        if len(number) != 13:
            return False
        weights = [2, 3, 4, 5, 6, 7, 8, 9, 2, 3, 4, 5]
        total = sum(int(number[index]) * weights[index] for index in range(12))
        check_digit = (11 - (total % 11)) % 10
        return check_digit == int(number[12])

    @staticmethod
    def _is_valid_th_tnin(number: str) -> bool:
        if len(number) != 13:
            return False
        total = sum(int(number[index]) * (13 - index) for index in range(12))
        check_digit = (11 - (total % 11)) % 10
        return check_digit == int(number[12])

    @staticmethod
    def _dedupe_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        unique_by_span: dict[tuple[int, int], dict[str, Any]] = {}
        for result in results:
            key = (result["start"], result["end"])
            current = unique_by_span.get(key)
            if current is None or result.get("score", 0.0) > current.get("score", 0.0):
                unique_by_span[key] = result

        deduped = list(unique_by_span.values())
        ranked = sorted(
            deduped,
            key=lambda item: (
                float(item.get("score", 0.0)),
                int(item["end"]) - int(item["start"]),
            ),
            reverse=True,
        )

        selected: list[dict[str, Any]] = []
        for candidate in ranked:
            start = int(candidate["start"])
            end = int(candidate["end"])
            overlaps = any(start < int(existing["end"]) and end > int(existing["start"]) for existing in selected)
            if not overlaps:
                selected.append(candidate)

        return sorted(selected, key=lambda item: (int(item["start"]), int(item["end"])))

    def _apply_action(
        self,
        text: str,
        detection: dict[str, Any],
        action: str,
        context: RuntimeContext,
    ) -> str:
        start = detection["start"]
        end = detection["end"]
        entity_type = detection["entity_type"]

        if action == "WARN":
            return text

        if action == "MASK_PARTIAL":
            original = text[start:end]
            masked = self._mask_partial(original)
            return text[:start] + masked + text[end:]

        if action == "ENCRYPT":
            original = text[start:end]
            token = f"<ENC_{uuid.uuid4().hex[:10]}>"
            context.encrypted_tokens[token] = original
            return text[:start] + token + text[end:]

        if action in {"ANONYMIZE", "REPLACE", "REDACT"}:
            replacement = "" if action == "REDACT" else f"<{entity_type}>"
            operator = {"type": "replace", "params": {"new_value": replacement}}
            return self._apply_presidio_anonymizer(text, detection, operator)

        return text

    def _apply_presidio_anonymizer(
        self,
        text: str,
        detection: dict[str, Any],
        operator: dict[str, Any],
    ) -> str:
        normalized_detection = {
            "start": int(detection["start"]),
            "end": int(detection["end"]),
            "entity_type": str(detection["entity_type"]),
            "score": float(detection.get("score", 0.0)),
        }

        payload_variants = [
            {
                "text": text,
                "analyzer_results": [normalized_detection],
                "operators": {
                    normalized_detection["entity_type"]: operator,
                },
            },
            {
                "text": text,
                "analyzer_results": [normalized_detection],
                "anonymizers": {
                    normalized_detection["entity_type"]: operator,
                },
            },
        ]

        last_response = None
        for payload in payload_variants:
            response = requests.post(
                f"{self.config.anonymizer_url}/anonymize",
                json=payload,
                timeout=20,
            )

            if response.status_code == 200:
                return response.json().get("text", text)

            last_response = response
            if response.status_code != 422:
                response.raise_for_status()

        error_payload = {
            "text_length": len(text),
            "text_sha256": sha256(text.encode("utf-8")).hexdigest(),
            "analyzer_results": [normalized_detection],
            "operators": {normalized_detection["entity_type"]: operator},
        }
        error_detail = ""
        if last_response is not None:
            error_detail = (
                f" status={last_response.status_code}"
                f" body_length={len(last_response.text)}"
            )
        raise requests.HTTPError(
            "Presidio anonymizer rejected request after trying known payload formats."
            f" payload={error_payload}{error_detail}"
        )

    def _resolve_action(self, entity_type: str) -> str:
        action = self.config.entity_actions.get(entity_type)
        if not action and entity_type == "SSN":
            action = self.config.entity_actions.get("US_SSN")
        return (action or "ANONYMIZE").upper()

    @staticmethod
    def _mask_partial(value: str) -> str:
        if len(value) <= 4:
            return "*" * len(value)
        return "*" * (len(value) - 4) + value[-4:]

    def _log_event(
        self,
        flow_name: str,
        direction: str,
        entity_type: str,
        score: float,
        action_taken: str,
        start: int,
        end: int,
    ) -> None:
        event = AuditEvent(
            timestamp=datetime.now(timezone.utc).isoformat(),
            flow_name=flow_name,
            direction=direction,
            entity_type=entity_type,
            score=round(score, 5),
            action_taken=action_taken,
            start=start,
            end=end,
        )
        self.audit_events.append(event)
        print(
            f"[AUDIT] flow={event.flow_name} direction={event.direction} "
            f"entity={event.entity_type} action={event.action_taken} "
            f"score={event.score} pos=({event.start},{event.end})"
        )

    def _log_incident(self, flow_name: str, direction: str, entity_type: str) -> None:
        incident = IncidentEvent(
            timestamp=datetime.now(timezone.utc).isoformat(),
            flow_name=flow_name,
            direction=direction,
            entity_type=entity_type,
            message="Critical entity detected",
        )
        self.incidents.append(incident)
        print(
            f"[INCIDENT] flow={incident.flow_name} direction={incident.direction} "
            f"entity={incident.entity_type} message={incident.message}"
        )


def load_config() -> GuardrailsConfig:
    actions_json = os.getenv("ENTITY_ACTIONS_JSON", "{}")
    parsed_actions = json.loads(actions_json)
    normalized = {key.upper(): value.upper() for key, value in parsed_actions.items()}

    return GuardrailsConfig(
        analyzer_url=os.getenv("PRESIDIO_ANALYZER_URL", "http://presidio-analyzer:3000"),
        anonymizer_url=os.getenv("PRESIDIO_ANONYMIZER_URL", "http://presidio-anonymizer:3000"),
        default_language=os.getenv("DEFAULT_LANGUAGE", "en"),
        block_mode=os.getenv("BLOCK_MODE", "true").lower() == "true",
        flow_name=os.getenv("FLOW_NAME", "mem_2550_spike"),
        entity_actions=normalized,
    )


def fake_llm_response(sanitized_input: str) -> str:
    return sanitized_input


def decrypt_round_trip_tokens(text: str, context: RuntimeContext) -> str:
    decrypted = text
    for token, original_value in context.encrypted_tokens.items():
        decrypted = decrypted.replace(token, original_value)
    return decrypted


def run_bidirectional_demo(guardrails: PresidioGuardrails, config: GuardrailsConfig) -> dict[str, Any]:
    print("\n=== Demo 1: Bidirectional LLM Guardrails (Entity-wise) ===")

    entity_inputs = {
        "CONTRACT_NUMBER": "Contract reference is CN-567890.",
        "CREDIT_CARD": "My credit card is 4111-1111-1111-1111.",
        "CRYPTO": "My BTC wallet is 1BoatSLRHtKNngkdXEeobR76b53LETtpyT.",
        "DATE_TIME": "Appointment time is 2026-03-21 14:30.",
        "EMAIL_ADDRESS": "Contact me at john.doe@example.com.",
        "EMPLOYEE_ID": "My employee id is EMP-98765.",
        "IBAN_CODE": "My IBAN is GB29NWBK60161331926819.",
        "IP_ADDRESS": "Source IP is 10.22.33.44.",
        "LOCATION": "I am located in Seattle.",
        "MAC_ADDRESS": "My device MAC is 00:1A:2B:3C:4D:5E.",
        "MEDICAL_LICENSE": "My medical license is MD-123456.",
        "NRP": "My nationality group is Indian.",
        "PASSPORT": "My passport number is P1234567.",
        "PERSON": "My name is John Doe.",
        "PHONE_NUMBER": "Call me at +1 (425) 555-9823.",
        "PROPRIETARY_CODE": "Internal code is PRC-ABC12345.",
        "US_BANK_NUMBER": "My bank account number is 123456789012.",
        "US_DRIVER_LICENSE": "My US driver license is D1234567.",
        "US_ITIN": "My US ITIN is 912-78-1234.",
        "US_MBI": "My Medicare MBI is 1EG4TE5MK73.",
        "US_NPI": "My provider NPI is 1234567893.",
        "US_PASSPORT": "My US passport is 123456789.",
        "US_SSN": "My US SSN is 123-45-6789.",
        "UK_NHS": "My UK NHS number is 943 476 5919.",
        "UK_NINO": "My UK NINO is QQ123456C.",
        "UK_PASSPORT": "My UK passport number is AB1234567.",
        "UK_POSTCODE": "My UK postcode is SW1A 1AA.",
        "UK_VEHICLE_REGISTRATION": "My UK vehicle plate is AB12 CDE.",
        "ES_NIF": "My Spanish NIF is 12345678Z.",
        "ES_NIE": "My Spanish NIE is X1234567L.",
        "IT_FISCAL_CODE": "My Italian fiscal code is RSSMRA85M01H501U.",
        "IT_DRIVER_LICENSE": "My Italian driver license is AB1234567.",
        "IT_VAT_CODE": "My Italian VAT code is 12345678903.",
        "IT_PASSPORT": "My Italian passport number is YA1234567.",
        "IT_IDENTITY_CARD": "My Italian identity card is CA12345AA.",
        "PL_PESEL": "My Polish PESEL is 44051401458.",
        "SG_NRIC_FIN": "My Singapore NRIC is S1234567D.",
        "SG_UEN": "My Singapore UEN is 201912345N.",
        "AU_ABN": "My Australian ABN is 51824753556.",
        "AU_ACN": "My Australian ACN is 004085616.",
        "AU_TFN": "My Australian TFN is 123456782.",
        "AU_MEDICARE": "My Australian Medicare is 2421414301.",
        "IN_PAN": "My Indian PAN is ABCDE1234F.",
        "IN_AADHAAR": "My Aadhaar number is 2345 6789 1234.",
        "IN_VEHICLE_REGISTRATION": "My India vehicle number is KA01AB1234.",
        "IN_VOTER": "My India voter id is ABC1234567.",
        "IN_PASSPORT": "My Indian passport is M1234567.",
        "IN_GSTIN": "My GSTIN is 27ABCDE1234F1Z5.",
        "FI_PERSONAL_IDENTITY_CODE": "My Finnish ID is 131052-308T.",
        "KR_DRIVER_LICENSE": "My Korea driver license is 11-12-123456-12.",
        "KR_FRN": "My Korea foreigner number is 900101-5123456.",
        "KR_PASSPORT": "My Korea passport is M12345678.",
        "KR_BRN": "My Korea BRN is 123-45-67895.",
        "KR_RRN": "My Korea resident number is 900101-1234568.",
        "NG_NIN": "My Nigeria NIN is 12345678901.",
        "NG_VEHICLE_REGISTRATION": "My Nigerian plate is ABC123DE.",
        "TH_TNIN": "My Thai national ID is 1101700203451.",
        "URL": "Please visit https://test.ai/dashboard.",
    }

    case_rows: list[dict[str, Any]] = []
    action_rows: list[dict[str, Any]] = []

    for entity_type, configured_action in sorted(config.entity_actions.items()):
        context = RuntimeContext()
        sample_user_input = entity_inputs.get(
            entity_type, f"Sample text containing {entity_type}."
        )
        flow_name = f"{config.flow_name}_bidirectional_{entity_type.lower()}"
        start_event_index = len(guardrails.audit_events)

        print(f"\n[{entity_type}] Raw user input: {sample_user_input}")

        pre_sanitized = "-"
        llm_output = "-"

        try:
            pre_sanitized, _ = guardrails.guard_text(
                text=sample_user_input,
                direction="pre_guard_input",
                context=context,
                flow_name=flow_name,
                language=config.default_language,
            )
            llm_output = fake_llm_response(pre_sanitized)
            llm_output_decrypted = decrypt_round_trip_tokens(llm_output, context)
            post_sanitized, _ = guardrails.guard_text(
                text=llm_output_decrypted,
                direction="post_guard_output",
                context=context,
                flow_name=flow_name,
                language=config.default_language,
            )

            print(f"[{entity_type}] Sanitized input to LLM (length={len(pre_sanitized)} chars)")
            print(f"[{entity_type}] Raw LLM output: <redacted>")
            print(f"[{entity_type}] Final output to user (length={len(post_sanitized)} chars)")

            case_rows.append(
                {
                    "entity_type": entity_type,
                    "configured_action": configured_action,
                    "raw_user_input": sample_user_input,
                    "status": "completed",
                    "sanitized_input": pre_sanitized,
                    "raw_llm_output": llm_output,
                    "final_output": post_sanitized,
                    "blocked_entity": "-",
                    "safe_error": "-",
                }
            )
        except GuardrailsBlockedError as blocked:
            safe_error = (
                "Your request cannot be processed because it contains "
                f"sensitive data type '{blocked.entity_type}'."
            )
            print(f"[{entity_type}] Safe error to user: {safe_error}")

            case_rows.append(
                {
                    "entity_type": entity_type,
                    "configured_action": configured_action,
                    "raw_user_input": sample_user_input,
                    "status": "blocked",
                    "sanitized_input": pre_sanitized,
                    "raw_llm_output": llm_output,
                    "final_output": "-",
                    "blocked_entity": blocked.entity_type,
                    "safe_error": safe_error,
                }
            )

        case_events = [
            event
            for event in guardrails.audit_events[start_event_index:]
            if event.flow_name == flow_name
            and event.direction in {"pre_guard_input", "post_guard_output"}
        ]
        action_rows.extend(
            [
                {
                    "flow_name": flow_name,
                    "direction": event.direction,
                    "entity_type": event.entity_type,
                    "action": event.action_taken,
                    "score": event.score,
                    "start": event.start,
                    "end": event.end,
                }
                for event in case_events
            ]
        )

    blocked_count = sum(1 for item in case_rows if item["status"] == "blocked")
    completed_count = sum(1 for item in case_rows if item["status"] == "completed")

    return {
        "status": "completed_with_entity_cases",
        "total_cases": len(case_rows),
        "blocked_cases": blocked_count,
        "completed_cases": completed_count,
        "cases": case_rows,
        "entity_action_rows": action_rows,
    }


def run_structured_demo(guardrails: PresidioGuardrails, config: GuardrailsConfig) -> dict[str, Any]:
    context = RuntimeContext()

    print("\n=== Demo 2: Structured & Semi-Structured (JSON/CSV/DataFrame) ===")

    json_payload = {
        "customer": "Alice Johnson",
        "contact": {
            "email": "alice.johnson@example.com",
            "ip": "10.10.1.14",
            "employee": "EMP-112233",
        },
        "notes": ["Call me at +1-206-555-1111", "Code PRC-ABC12345"],
    }

    print("Input JSON:")
    print(json.dumps(json_payload, indent=2))

    sanitized_json = guardrails.scan_json_payload(
        payload=json_payload,
        context=context,
        flow_name=f"{config.flow_name}_structured_json",
        language=config.default_language,
    )

    print("Sanitized JSON has been computed.")

    csv_payload = (
        "name,email,employee_id,comment\n"
        "Bob,bob@example.com,EMP-445566,IP 172.16.0.7 and CN-567890\n"
        "Charlie,charlie@example.com,EMP-778899,No issues\n"
    )

    print("Input CSV:")
    print(csv_payload)

    sanitized_csv = guardrails.scan_csv_payload(
        csv_text=csv_payload,
        context=context,
        flow_name=f"{config.flow_name}_structured_csv",
        language=config.default_language,
    )

    print("Sanitized CSV:")
    print(sanitized_csv)
    return {
        "input_json": json_payload,
        "sanitized_json": sanitized_json,
        "input_csv": csv_payload,
        "sanitized_csv": sanitized_csv,
    }


def _md_escape(value: Any) -> str:
    text = str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "\\|")
        .replace("\n", "<br>")
    )


def _markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    header_row = "| " + " | ".join(headers) + " |"
    separator_row = "| " + " | ".join(["---"] * len(headers)) + " |"
    data_rows = ["| " + " | ".join(_md_escape(cell) for cell in row) + " |" for row in rows]
    return "\n".join([header_row, separator_row, *data_rows])


def write_readable_report(
    config: GuardrailsConfig,
    guardrails: PresidioGuardrails,
    bidirectional: dict[str, Any],
    structured: dict[str, Any],
    output_path: str,
) -> None:
    now = datetime.now(timezone.utc).isoformat()

    summary_rows = [
        ["Generated At (UTC)", now],
        ["Flow Name", config.flow_name],
        ["Default Language", config.default_language],
        ["Block Mode", config.block_mode],
        ["Audit Events", len(guardrails.audit_events)],
        ["Incident Events", len(guardrails.incidents)],
        ["Bidirectional Status", bidirectional.get("status", "unknown")],
        ["Bidirectional Cases", bidirectional.get("total_cases", 0)],
        ["Bidirectional Completed Cases", bidirectional.get("completed_cases", 0)],
        ["Bidirectional Blocked Cases", bidirectional.get("blocked_cases", 0)],
    ]

    action_rows = [[entity, action] for entity, action in sorted(config.entity_actions.items())]

    audit_rows = [
        [
            event.timestamp,
            event.flow_name,
            event.direction,
            event.entity_type,
            event.score,
            event.action_taken,
            event.start,
            event.end,
        ]
        for event in guardrails.audit_events
    ]
    if not audit_rows:
        audit_rows = [["-", "-", "-", "-", "-", "-", "-", "-"]]

    incident_rows = [
        [
            incident.timestamp,
            incident.flow_name,
            incident.direction,
            incident.entity_type,
            incident.message,
        ]
        for incident in guardrails.incidents
    ]
    if not incident_rows:
        incident_rows = [["-", "-", "-", "-", "-"]]

    bidirectional_case_rows = [
        [
            case.get("entity_type", "-"),
            case.get("configured_action", "-"),
            case.get("status", "-"),
            case.get("raw_user_input", "-"),
            case.get("sanitized_input", "-"),
            case.get("blocked_entity", "-"),
            case.get("safe_error", "-"),
        ]
        for case in bidirectional.get("cases", [])
    ]
    if not bidirectional_case_rows:
        bidirectional_case_rows = [["-", "-", "-", "-", "-", "-", "-"]]

    bidirectional_entity_action_rows = [
        [
            row.get("flow_name", "-"),
            row.get("direction", "-"),
            row.get("entity_type", "-"),
            row.get("action", "-"),
            row.get("score", "-"),
            row.get("start", "-"),
            row.get("end", "-"),
        ]
        for row in bidirectional.get("entity_action_rows", [])
    ]
    if not bidirectional_entity_action_rows:
        bidirectional_entity_action_rows = [["-", "-", "-", "-", "-", "-", "-"]]

    structured_rows = [
        ["Input JSON", json.dumps(structured.get("input_json", {}), indent=2)],
        ["Sanitized JSON", json.dumps(structured.get("sanitized_json", {}), indent=2)],
        ["Input CSV", structured.get("input_csv", "")],
        ["Sanitized CSV", structured.get("sanitized_csv", "")],
    ]

    report_lines = [
        "# MEM-2550 Guardrails Spike Report",
        "",
        "## Summary",
        _markdown_table(["Metric", "Value"], summary_rows),
        "",
        "## Entity Actions",
        _markdown_table(["Entity Type", "Configured Action"], action_rows or [["-", "-"]]),
        "",
        "## Bidirectional LLM Demo",
        _markdown_table(
            [
                "Entity Type",
                "Configured Action",
                "Status",
                "Raw User Input",
                "Sanitized Input",
                "Blocked Entity",
                "Safe Error",
            ],
            bidirectional_case_rows,
        ),
        "",
        "### Bidirectional Entity Actions (Separate Entries)",
        _markdown_table(
            ["Flow", "Direction", "Entity Type", "Action", "Score", "Start", "End"],
            bidirectional_entity_action_rows,
        ),
        "",
        "## Structured/Semi-Structured Demo",
        _markdown_table(["Field", "Value"], structured_rows),
        "",
        "## Audit Events",
        _markdown_table(
            [
                "Timestamp",
                "Flow",
                "Direction",
                "Entity",
                "Score",
                "Action",
                "Start",
                "End",
            ],
            audit_rows,
        ),
        "",
        "## Incidents",
        _markdown_table(["Timestamp", "Flow", "Direction", "Entity", "Message"], incident_rows),
        "",
        "_No raw PII values are stored in this report's audit/incident tables._",
    ]

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as report_file:
        report_file.write("\n".join(report_lines))


def print_configuration(config: GuardrailsConfig) -> None:
    print("=== MEM-2550 Presidio Guardrails Spike ===")
    print(f"Analyzer URL: {config.analyzer_url}")
    print(f"Anonymizer URL: {config.anonymizer_url}")
    print(f"Default language: {config.default_language}")
    print(f"Block mode: {config.block_mode}")
    print("Entity actions:")
    for entity, action in sorted(config.entity_actions.items()):
        print(f"  - {entity}: {action}")


def main() -> None:
    output_dir = os.getenv("OUTPUT_DIR", "/app/output")
    output_file_name = os.getenv("OUTPUT_FILE_NAME", "guardrails_spike_report.md")
    output_path = os.path.join(output_dir, output_file_name)

    config = load_config()
    guardrails = PresidioGuardrails(config)

    print_configuration(config)
    print("\nWaiting for Presidio containers to become ready...")
    guardrails.wait_for_services()
    print("Presidio analyzer and anonymizer are ready.")

    bidirectional = run_bidirectional_demo(guardrails, config)
    structured = run_structured_demo(guardrails, config)

    write_readable_report(
        config=config,
        guardrails=guardrails,
        bidirectional=bidirectional,
        structured=structured,
        output_path=output_path,
    )
    print(f"\nSaved readable report to: {output_path}")
    print("Spike execution completed.")


if __name__ == "__main__":
    main()
