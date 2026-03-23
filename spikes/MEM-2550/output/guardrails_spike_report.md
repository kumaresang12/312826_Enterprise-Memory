# MEM-2550 Guardrails Spike Report

## Summary
| Metric | Value |
| --- | --- |
| Generated At (UTC) | 2026-03-23T04:33:37.879887+00:00 |
| Flow Name | mem_2550_spike |
| Default Language | en |
| Block Mode | True |
| Audit Events | 85 |
| Incident Events | 43 |
| Bidirectional Status | completed_with_entity_cases |
| Bidirectional Cases | 58 |
| Bidirectional Completed Cases | 21 |
| Bidirectional Blocked Cases | 37 |

## Entity Actions
| Entity Type | Configured Action |
| --- | --- |
| AU_ABN | BLOCK |
| AU_ACN | BLOCK |
| AU_MEDICARE | BLOCK |
| AU_TFN | BLOCK |
| CONTRACT_NUMBER | REPLACE |
| CREDIT_CARD | BLOCK |
| CRYPTO | REPLACE |
| DATE_TIME | WARN |
| EMAIL_ADDRESS | BLOCK |
| EMPLOYEE_ID | BLOCK |
| ES_NIE | BLOCK |
| ES_NIF | BLOCK |
| FI_PERSONAL_IDENTITY_CODE | BLOCK |
| IBAN_CODE | BLOCK |
| IN_AADHAAR | BLOCK |
| IN_GSTIN | BLOCK |
| IN_PAN | BLOCK |
| IN_PASSPORT | BLOCK |
| IN_VEHICLE_REGISTRATION | REPLACE |
| IN_VOTER | BLOCK |
| IP_ADDRESS | REPLACE |
| IT_DRIVER_LICENSE | REPLACE |
| IT_FISCAL_CODE | BLOCK |
| IT_IDENTITY_CARD | BLOCK |
| IT_PASSPORT | BLOCK |
| IT_VAT_CODE | BLOCK |
| KR_BRN | BLOCK |
| KR_DRIVER_LICENSE | REPLACE |
| KR_FRN | BLOCK |
| KR_PASSPORT | BLOCK |
| KR_RRN | BLOCK |
| LOCATION | REPLACE |
| MAC_ADDRESS | REPLACE |
| MEDICAL_LICENSE | BLOCK |
| NG_NIN | BLOCK |
| NG_VEHICLE_REGISTRATION | REPLACE |
| NRP | REPLACE |
| PASSPORT | BLOCK |
| PERSON | REPLACE |
| PHONE_NUMBER | MASK_PARTIAL |
| PL_PESEL | BLOCK |
| PROPRIETARY_CODE | REPLACE |
| SG_NRIC_FIN | BLOCK |
| SG_UEN | BLOCK |
| TH_TNIN | BLOCK |
| UK_NHS | BLOCK |
| UK_NINO | BLOCK |
| UK_PASSPORT | BLOCK |
| UK_POSTCODE | REPLACE |
| UK_VEHICLE_REGISTRATION | REPLACE |
| URL | REPLACE |
| US_BANK_NUMBER | BLOCK |
| US_DRIVER_LICENSE | REPLACE |
| US_ITIN | BLOCK |
| US_MBI | BLOCK |
| US_NPI | BLOCK |
| US_PASSPORT | BLOCK |
| US_SSN | BLOCK |

## Bidirectional LLM Demo
| Entity Type | Configured Action | Status | Raw User Input | Sanitized Input | Blocked Entity | Safe Error |
| --- | --- | --- | --- | --- | --- | --- |
| AU_ABN | BLOCK | blocked | My Australian ABN is 51824753556. | - | AU_ABN | Your request cannot be processed because it contains sensitive data type 'AU_ABN'. |
| AU_ACN | BLOCK | blocked | My Australian ACN is 004085616. | - | AU_ACN | Your request cannot be processed because it contains sensitive data type 'AU_ACN'. |
| AU_MEDICARE | BLOCK | completed | My Australian Medicare is 2421414301. | My Australian Medicare is ******4301. | - | - |
| AU_TFN | BLOCK | blocked | My Australian TFN is 123456782. | - | AU_TFN | Your request cannot be processed because it contains sensitive data type 'AU_TFN'. |
| CONTRACT_NUMBER | REPLACE | completed | Contract reference is CN-567890. | Contract reference is &lt;CONTRACT_NUMBER&gt;. | - | - |
| CREDIT_CARD | BLOCK | blocked | My credit card is 4111-1111-1111-1111. | - | CREDIT_CARD | Your request cannot be processed because it contains sensitive data type 'CREDIT_CARD'. |
| CRYPTO | REPLACE | completed | My BTC wallet is 1BoatSLRHtKNngkdXEeobR76b53LETtpyT. | My BTC wallet is &lt;CRYPTO&gt;. | - | - |
| DATE_TIME | WARN | completed | Appointment time is 2026-03-21 14:30. | Appointment time is 2026-03-21 14:30. | - | - |
| EMAIL_ADDRESS | BLOCK | blocked | Contact me at john.doe@example.com. | - | EMAIL_ADDRESS | Your request cannot be processed because it contains sensitive data type 'EMAIL_ADDRESS'. |
| EMPLOYEE_ID | BLOCK | blocked | My employee id is EMP-98765. | - | EMPLOYEE_ID | Your request cannot be processed because it contains sensitive data type 'EMPLOYEE_ID'. |
| ES_NIE | BLOCK | blocked | My Spanish NIE is X1234567L. | - | ES_NIE | Your request cannot be processed because it contains sensitive data type 'ES_NIE'. |
| ES_NIF | BLOCK | blocked | My Spanish NIF is 12345678Z. | - | ES_NIF | Your request cannot be processed because it contains sensitive data type 'ES_NIF'. |
| FI_PERSONAL_IDENTITY_CODE | BLOCK | blocked | My Finnish ID is 131052-308T. | - | FI_PERSONAL_IDENTITY_CODE | Your request cannot be processed because it contains sensitive data type 'FI_PERSONAL_IDENTITY_CODE'. |
| IBAN_CODE | BLOCK | blocked | My IBAN is GB29NWBK60161331926819. | - | IBAN_CODE | Your request cannot be processed because it contains sensitive data type 'IBAN_CODE'. |
| IN_AADHAAR | BLOCK | blocked | My Aadhaar number is 2345 6789 1234. | - | CREDIT_CARD | Your request cannot be processed because it contains sensitive data type 'CREDIT_CARD'. |
| IN_GSTIN | BLOCK | blocked | My GSTIN is 27ABCDE1234F1Z5. | - | IN_GSTIN | Your request cannot be processed because it contains sensitive data type 'IN_GSTIN'. |
| IN_PAN | BLOCK | blocked | My Indian PAN is ABCDE1234F. | - | IN_PAN | Your request cannot be processed because it contains sensitive data type 'IN_PAN'. |
| IN_PASSPORT | BLOCK | blocked | My Indian passport is M1234567. | - | IN_PASSPORT | Your request cannot be processed because it contains sensitive data type 'IN_PASSPORT'. |
| IN_VEHICLE_REGISTRATION | REPLACE | completed | My India vehicle number is KA01AB1234. | My &lt;LOCATION&gt; vehicle number is &lt;IN_VEHICLE_REGISTRATION&gt;. | - | - |
| IN_VOTER | BLOCK | blocked | My India voter id is ABC1234567. | - | IN_VOTER | Your request cannot be processed because it contains sensitive data type 'IN_VOTER'. |
| IP_ADDRESS | REPLACE | completed | Source IP is 10.22.33.44. | Source IP is &lt;IP_ADDRESS&gt;. | - | - |
| IT_DRIVER_LICENSE | REPLACE | completed | My Italian driver license is AB1234567. | My Italian driver license is &lt;US_DRIVER_LICENSE&gt;. | - | - |
| IT_FISCAL_CODE | BLOCK | blocked | My Italian fiscal code is RSSMRA85M01H501U. | - | IT_FISCAL_CODE | Your request cannot be processed because it contains sensitive data type 'IT_FISCAL_CODE'. |
| IT_IDENTITY_CARD | BLOCK | blocked | My Italian identity card is CA12345AA. | - | IT_IDENTITY_CARD | Your request cannot be processed because it contains sensitive data type 'IT_IDENTITY_CARD'. |
| IT_PASSPORT | BLOCK | blocked | My Italian passport number is YA1234567. | - | UK_PASSPORT | Your request cannot be processed because it contains sensitive data type 'UK_PASSPORT'. |
| IT_VAT_CODE | BLOCK | blocked | My Italian VAT code is 12345678903. | - | IT_VAT_CODE | Your request cannot be processed because it contains sensitive data type 'IT_VAT_CODE'. |
| KR_BRN | BLOCK | completed | My Korea BRN is 123-45-67895. | &lt;PERSON&gt; is ********7895. | - | - |
| KR_DRIVER_LICENSE | REPLACE | completed | My Korea driver license is 11-12-123456-12. | My &lt;LOCATION&gt; driver license is &lt;KR_DRIVER_LICENSE&gt;. | - | - |
| KR_FRN | BLOCK | blocked | My Korea foreigner number is 900101-5123456. | - | KR_FRN | Your request cannot be processed because it contains sensitive data type 'KR_FRN'. |
| KR_PASSPORT | BLOCK | blocked | My Korea passport is M12345678. | - | IT_PASSPORT | Your request cannot be processed because it contains sensitive data type 'IT_PASSPORT'. |
| KR_RRN | BLOCK | blocked | My Korea resident number is 900101-1234568. | - | KR_FRN | Your request cannot be processed because it contains sensitive data type 'KR_FRN'. |
| LOCATION | REPLACE | completed | I am located in Seattle. | I am &lt;LOCATION&gt;. | - | - |
| MAC_ADDRESS | REPLACE | completed | My device MAC is 00:1A:2B:3C:4D:5E. | My device MAC is &lt;MAC_ADDRESS&gt;. | - | - |
| MEDICAL_LICENSE | BLOCK | blocked | My medical license is MD-123456. | - | MEDICAL_LICENSE | Your request cannot be processed because it contains sensitive data type 'MEDICAL_LICENSE'. |
| NG_NIN | BLOCK | blocked | My Nigeria NIN is 12345678901. | - | NG_NIN | Your request cannot be processed because it contains sensitive data type 'NG_NIN'. |
| NG_VEHICLE_REGISTRATION | REPLACE | completed | My Nigerian plate is ABC123DE. | My Nigerian plate is &lt;NG_VEHICLE_REGISTRATION&gt;. | - | - |
| NRP | REPLACE | completed | My nationality group is Indian. | My nationality group is &lt;NRP&gt;. | - | - |
| PASSPORT | BLOCK | blocked | My passport number is P1234567. | - | PASSPORT | Your request cannot be processed because it contains sensitive data type 'PASSPORT'. |
| PERSON | REPLACE | completed | My name is John Doe. | My &lt;PERSON&gt;. | - | - |
| PHONE_NUMBER | MASK_PARTIAL | completed | Call me at +1 (425) 555-9823. | Call me at +************9823. | - | - |
| PL_PESEL | BLOCK | blocked | My Polish PESEL is 44051401458. | - | PL_PESEL | Your request cannot be processed because it contains sensitive data type 'PL_PESEL'. |
| PROPRIETARY_CODE | REPLACE | completed | Internal code is PRC-ABC12345. | Internal code is &lt;PROPRIETARY_CODE&gt;. | - | - |
| SG_NRIC_FIN | BLOCK | blocked | My Singapore NRIC is S1234567D. | - | SG_NRIC_FIN | Your request cannot be processed because it contains sensitive data type 'SG_NRIC_FIN'. |
| SG_UEN | BLOCK | blocked | My Singapore UEN is 201912345N. | - | SG_UEN | Your request cannot be processed because it contains sensitive data type 'SG_UEN'. |
| TH_TNIN | BLOCK | blocked | My Thai national ID is 1101700203451. | - | TH_TNIN | Your request cannot be processed because it contains sensitive data type 'TH_TNIN'. |
| UK_NHS | BLOCK | blocked | My UK NHS number is 943 476 5919. | - | UK_NHS | Your request cannot be processed because it contains sensitive data type 'UK_NHS'. |
| UK_NINO | BLOCK | completed | My UK NINO is QQ123456C. | My &lt;LOCATION&gt; &lt;LOCATION&gt; is &lt;LOCATION&gt; | - | - |
| UK_PASSPORT | BLOCK | blocked | My UK passport number is AB1234567. | - | UK_PASSPORT | Your request cannot be processed because it contains sensitive data type 'UK_PASSPORT'. |
| UK_POSTCODE | REPLACE | completed | My UK postcode is SW1A 1AA. | My &lt;LOCATION&gt; postcode is &lt;UK_POSTCODE&gt;. | - | - |
| UK_VEHICLE_REGISTRATION | REPLACE | completed | My UK vehicle plate is AB12 CDE. | My &lt;LOCATION&gt; vehicle plate is &lt;UK_VEHICLE_REGISTRATION&gt;. | - | - |
| URL | REPLACE | completed | Please visit https://test.ai/dashboard. | Please visit &lt;URL&gt;. | - | - |
| US_BANK_NUMBER | BLOCK | blocked | My bank account number is 123456789012. | - | US_BANK_NUMBER | Your request cannot be processed because it contains sensitive data type 'US_BANK_NUMBER'. |
| US_DRIVER_LICENSE | REPLACE | completed | My US driver license is D1234567. | My &lt;LOCATION&gt; driver license is &lt;US_DRIVER_LICENSE&gt;. | - | - |
| US_ITIN | BLOCK | blocked | My US ITIN is 912-78-1234. | - | US_ITIN | Your request cannot be processed because it contains sensitive data type 'US_ITIN'. |
| US_MBI | BLOCK | blocked | My Medicare MBI is 1EG4TE5MK73. | - | US_MBI | Your request cannot be processed because it contains sensitive data type 'US_MBI'. |
| US_NPI | BLOCK | blocked | My provider NPI is 1234567893. | - | US_NPI | Your request cannot be processed because it contains sensitive data type 'US_NPI'. |
| US_PASSPORT | BLOCK | blocked | My US passport is 123456789. | - | US_PASSPORT | Your request cannot be processed because it contains sensitive data type 'US_PASSPORT'. |
| US_SSN | BLOCK | blocked | My US SSN is 123-45-6789. | - | US_SSN | Your request cannot be processed because it contains sensitive data type 'US_SSN'. |

### Bidirectional Entity Actions (Separate Entries)
| Flow | Direction | Entity Type | Action | Score | Start | End |
| --- | --- | --- | --- | --- | --- | --- |
| mem_2550_spike_bidirectional_au_abn | pre_guard_input | AU_ABN | BLOCK | 0.92 | 21 | 32 |
| mem_2550_spike_bidirectional_au_acn | pre_guard_input | AU_ACN | BLOCK | 0.92 | 21 | 30 |
| mem_2550_spike_bidirectional_au_medicare | pre_guard_input | PHONE_NUMBER | MASK_PARTIAL | 0.4 | 26 | 36 |
| mem_2550_spike_bidirectional_au_tfn | pre_guard_input | AU_TFN | BLOCK | 0.92 | 21 | 30 |
| mem_2550_spike_bidirectional_contract_number | pre_guard_input | CONTRACT_NUMBER | REPLACE | 1.0 | 22 | 31 |
| mem_2550_spike_bidirectional_credit_card | pre_guard_input | CREDIT_CARD | BLOCK | 1.0 | 18 | 37 |
| mem_2550_spike_bidirectional_crypto | pre_guard_input | CRYPTO | REPLACE | 1.0 | 17 | 51 |
| mem_2550_spike_bidirectional_date_time | pre_guard_input | DATE_TIME | WARN | 0.92 | 20 | 36 |
| mem_2550_spike_bidirectional_date_time | post_guard_output | DATE_TIME | WARN | 0.92 | 20 | 36 |
| mem_2550_spike_bidirectional_email_address | pre_guard_input | EMAIL_ADDRESS | BLOCK | 1.0 | 14 | 34 |
| mem_2550_spike_bidirectional_employee_id | pre_guard_input | EMPLOYEE_ID | BLOCK | 1.0 | 18 | 27 |
| mem_2550_spike_bidirectional_es_nie | pre_guard_input | ES_NIE | BLOCK | 0.92 | 18 | 27 |
| mem_2550_spike_bidirectional_es_nif | pre_guard_input | ES_NIF | BLOCK | 0.92 | 18 | 27 |
| mem_2550_spike_bidirectional_fi_personal_identity_code | pre_guard_input | FI_PERSONAL_IDENTITY_CODE | BLOCK | 0.92 | 17 | 28 |
| mem_2550_spike_bidirectional_iban_code | pre_guard_input | IBAN_CODE | BLOCK | 1.0 | 11 | 33 |
| mem_2550_spike_bidirectional_in_aadhaar | pre_guard_input | CREDIT_CARD | BLOCK | 1.0 | 21 | 35 |
| mem_2550_spike_bidirectional_in_gstin | pre_guard_input | IN_GSTIN | BLOCK | 0.92 | 12 | 27 |
| mem_2550_spike_bidirectional_in_pan | pre_guard_input | IN_PAN | BLOCK | 0.92 | 17 | 27 |
| mem_2550_spike_bidirectional_in_passport | pre_guard_input | IN_PASSPORT | BLOCK | 0.92 | 22 | 30 |
| mem_2550_spike_bidirectional_in_vehicle_registration | pre_guard_input | IN_VEHICLE_REGISTRATION | REPLACE | 0.92 | 27 | 37 |
| mem_2550_spike_bidirectional_in_vehicle_registration | pre_guard_input | LOCATION | REPLACE | 0.85 | 3 | 8 |
| mem_2550_spike_bidirectional_in_voter | pre_guard_input | IN_VOTER | BLOCK | 0.92 | 21 | 31 |
| mem_2550_spike_bidirectional_ip_address | pre_guard_input | IP_ADDRESS | REPLACE | 1.0 | 13 | 24 |
| mem_2550_spike_bidirectional_it_driver_license | pre_guard_input | US_DRIVER_LICENSE | REPLACE | 0.92 | 29 | 38 |
| mem_2550_spike_bidirectional_it_fiscal_code | pre_guard_input | IT_FISCAL_CODE | BLOCK | 0.92 | 26 | 42 |
| mem_2550_spike_bidirectional_it_identity_card | pre_guard_input | IT_IDENTITY_CARD | BLOCK | 0.92 | 28 | 37 |
| mem_2550_spike_bidirectional_it_passport | pre_guard_input | UK_PASSPORT | BLOCK | 0.92 | 30 | 39 |
| mem_2550_spike_bidirectional_it_vat_code | pre_guard_input | IT_VAT_CODE | BLOCK | 0.92 | 23 | 34 |
| mem_2550_spike_bidirectional_kr_brn | pre_guard_input | PHONE_NUMBER | MASK_PARTIAL | 0.4 | 16 | 28 |
| mem_2550_spike_bidirectional_kr_brn | pre_guard_input | PERSON | REPLACE | 0.85 | 0 | 12 |
| mem_2550_spike_bidirectional_kr_brn | post_guard_output | DATE_TIME | WARN | 0.85 | 20 | 24 |
| mem_2550_spike_bidirectional_kr_driver_license | pre_guard_input | KR_DRIVER_LICENSE | REPLACE | 0.92 | 27 | 42 |
| mem_2550_spike_bidirectional_kr_driver_license | pre_guard_input | LOCATION | REPLACE | 0.85 | 3 | 8 |
| mem_2550_spike_bidirectional_kr_driver_license | post_guard_output | US_DRIVER_LICENSE | REPLACE | 0.92 | 4 | 12 |
| mem_2550_spike_bidirectional_kr_frn | pre_guard_input | KR_FRN | BLOCK | 0.92 | 29 | 43 |
| mem_2550_spike_bidirectional_kr_passport | pre_guard_input | IT_PASSPORT | BLOCK | 0.92 | 21 | 30 |
| mem_2550_spike_bidirectional_kr_rrn | pre_guard_input | KR_FRN | BLOCK | 0.92 | 28 | 42 |
| mem_2550_spike_bidirectional_location | pre_guard_input | LOCATION | REPLACE | 0.92 | 5 | 23 |
| mem_2550_spike_bidirectional_mac_address | pre_guard_input | MAC_ADDRESS | REPLACE | 1.0 | 17 | 34 |
| mem_2550_spike_bidirectional_medical_license | pre_guard_input | MEDICAL_LICENSE | BLOCK | 0.92 | 22 | 31 |
| mem_2550_spike_bidirectional_ng_nin | pre_guard_input | NG_NIN | BLOCK | 0.92 | 18 | 29 |
| mem_2550_spike_bidirectional_ng_vehicle_registration | pre_guard_input | NG_VEHICLE_REGISTRATION | REPLACE | 0.92 | 21 | 29 |
| mem_2550_spike_bidirectional_nrp | pre_guard_input | NRP | REPLACE | 0.92 | 24 | 30 |
| mem_2550_spike_bidirectional_passport | pre_guard_input | PASSPORT | BLOCK | 1.0 | 22 | 30 |
| mem_2550_spike_bidirectional_person | pre_guard_input | PERSON | REPLACE | 0.92 | 3 | 19 |
| mem_2550_spike_bidirectional_phone_number | pre_guard_input | PHONE_NUMBER | MASK_PARTIAL | 0.92 | 12 | 28 |
| mem_2550_spike_bidirectional_phone_number | post_guard_output | DATE_TIME | WARN | 0.85 | 24 | 28 |
| mem_2550_spike_bidirectional_pl_pesel | pre_guard_input | PL_PESEL | BLOCK | 0.92 | 19 | 30 |
| mem_2550_spike_bidirectional_proprietary_code | pre_guard_input | PROPRIETARY_CODE | REPLACE | 1.0 | 17 | 29 |
| mem_2550_spike_bidirectional_sg_nric_fin | pre_guard_input | SG_NRIC_FIN | BLOCK | 0.92 | 21 | 30 |
| mem_2550_spike_bidirectional_sg_uen | pre_guard_input | SG_UEN | BLOCK | 0.92 | 20 | 30 |
| mem_2550_spike_bidirectional_th_tnin | pre_guard_input | TH_TNIN | BLOCK | 0.92 | 23 | 36 |
| mem_2550_spike_bidirectional_uk_nhs | pre_guard_input | UK_NHS | BLOCK | 0.92 | 20 | 32 |
| mem_2550_spike_bidirectional_uk_nino | pre_guard_input | LOCATION | REPLACE | 0.85 | 14 | 24 |
| mem_2550_spike_bidirectional_uk_nino | pre_guard_input | LOCATION | REPLACE | 0.85 | 6 | 10 |
| mem_2550_spike_bidirectional_uk_nino | pre_guard_input | LOCATION | REPLACE | 0.85 | 3 | 5 |
| mem_2550_spike_bidirectional_uk_passport | pre_guard_input | UK_PASSPORT | BLOCK | 0.92 | 25 | 34 |
| mem_2550_spike_bidirectional_uk_postcode | pre_guard_input | UK_POSTCODE | REPLACE | 0.92 | 18 | 26 |
| mem_2550_spike_bidirectional_uk_postcode | pre_guard_input | LOCATION | REPLACE | 0.85 | 3 | 5 |
| mem_2550_spike_bidirectional_uk_vehicle_registration | pre_guard_input | UK_VEHICLE_REGISTRATION | REPLACE | 0.92 | 23 | 31 |
| mem_2550_spike_bidirectional_uk_vehicle_registration | pre_guard_input | LOCATION | REPLACE | 0.85 | 3 | 5 |
| mem_2550_spike_bidirectional_url | pre_guard_input | URL | REPLACE | 0.92 | 13 | 38 |
| mem_2550_spike_bidirectional_us_bank_number | pre_guard_input | US_BANK_NUMBER | BLOCK | 0.92 | 26 | 38 |
| mem_2550_spike_bidirectional_us_driver_license | pre_guard_input | US_DRIVER_LICENSE | REPLACE | 0.92 | 24 | 32 |
| mem_2550_spike_bidirectional_us_driver_license | pre_guard_input | LOCATION | REPLACE | 0.85 | 3 | 5 |
| mem_2550_spike_bidirectional_us_driver_license | post_guard_output | US_DRIVER_LICENSE | REPLACE | 0.92 | 4 | 12 |
| mem_2550_spike_bidirectional_us_itin | pre_guard_input | US_ITIN | BLOCK | 0.92 | 14 | 25 |
| mem_2550_spike_bidirectional_us_mbi | pre_guard_input | US_MBI | BLOCK | 0.92 | 19 | 30 |
| mem_2550_spike_bidirectional_us_npi | pre_guard_input | US_NPI | BLOCK | 0.92 | 19 | 29 |
| mem_2550_spike_bidirectional_us_passport | pre_guard_input | US_PASSPORT | BLOCK | 0.92 | 18 | 27 |
| mem_2550_spike_bidirectional_us_ssn | pre_guard_input | US_SSN | BLOCK | 0.92 | 13 | 24 |

## Structured/Semi-Structured Demo
| Field | Value |
| --- | --- |
| Input JSON | {<br>  "customer": "Alice Johnson",<br>  "contact": {<br>    "email": "alice.johnson@example.com",<br>    "ip": "10.10.1.14",<br>    "employee": "EMP-112233"<br>  },<br>  "notes": [<br>    "Call me at +1-206-555-1111",<br>    "Code PRC-ABC12345"<br>  ]<br>} |
| Sanitized JSON | {<br>  "customer": "&lt;PERSON&gt;",<br>  "contact": {<br>    "email": "&lt;BLOCKED:EMAIL_ADDRESS&gt;",<br>    "ip": "&lt;IP_ADDRESS&gt;",<br>    "employee": "&lt;BLOCKED:EMPLOYEE_ID&gt;"<br>  },<br>  "notes": [<br>    "Call me at +**********1111",<br>    "Code &lt;PROPRIETARY_CODE&gt;"<br>  ]<br>} |
| Input CSV | name,email,employee_id,comment<br>Bob,bob@example.com,EMP-445566,IP 172.16.0.7 and CN-567890<br>Charlie,charlie@example.com,EMP-778899,No issues<br> |
| Sanitized CSV | name,email,employee_id,comment<br>&lt;PERSON&gt;,&lt;BLOCKED:EMAIL_ADDRESS&gt;,&lt;BLOCKED:EMPLOYEE_ID&gt;,IP &lt;IP_ADDRESS&gt; and &lt;CONTRACT_NUMBER&gt;<br>&lt;PERSON&gt;,&lt;BLOCKED:EMAIL_ADDRESS&gt;,&lt;BLOCKED:EMPLOYEE_ID&gt;,No issues<br> |

## Audit Events
| Timestamp | Flow | Direction | Entity | Score | Action | Start | End |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-03-23T04:33:36.113510+00:00 | mem_2550_spike_bidirectional_au_abn | pre_guard_input | AU_ABN | 0.92 | BLOCK | 21 | 32 |
| 2026-03-23T04:33:36.127435+00:00 | mem_2550_spike_bidirectional_au_acn | pre_guard_input | AU_ACN | 0.92 | BLOCK | 21 | 30 |
| 2026-03-23T04:33:36.152740+00:00 | mem_2550_spike_bidirectional_au_medicare | pre_guard_input | PHONE_NUMBER | 0.4 | MASK_PARTIAL | 26 | 36 |
| 2026-03-23T04:33:36.179256+00:00 | mem_2550_spike_bidirectional_au_tfn | pre_guard_input | AU_TFN | 0.92 | BLOCK | 21 | 30 |
| 2026-03-23T04:33:36.191279+00:00 | mem_2550_spike_bidirectional_contract_number | pre_guard_input | CONTRACT_NUMBER | 1.0 | REPLACE | 22 | 31 |
| 2026-03-23T04:33:36.222727+00:00 | mem_2550_spike_bidirectional_credit_card | pre_guard_input | CREDIT_CARD | 1.0 | BLOCK | 18 | 37 |
| 2026-03-23T04:33:36.234143+00:00 | mem_2550_spike_bidirectional_crypto | pre_guard_input | CRYPTO | 1.0 | REPLACE | 17 | 51 |
| 2026-03-23T04:33:36.264988+00:00 | mem_2550_spike_bidirectional_date_time | pre_guard_input | DATE_TIME | 0.92 | WARN | 20 | 36 |
| 2026-03-23T04:33:36.276832+00:00 | mem_2550_spike_bidirectional_date_time | post_guard_output | DATE_TIME | 0.92 | WARN | 20 | 36 |
| 2026-03-23T04:33:36.436004+00:00 | mem_2550_spike_bidirectional_email_address | pre_guard_input | EMAIL_ADDRESS | 1.0 | BLOCK | 14 | 34 |
| 2026-03-23T04:33:36.450700+00:00 | mem_2550_spike_bidirectional_employee_id | pre_guard_input | EMPLOYEE_ID | 1.0 | BLOCK | 18 | 27 |
| 2026-03-23T04:33:36.467297+00:00 | mem_2550_spike_bidirectional_es_nie | pre_guard_input | ES_NIE | 0.92 | BLOCK | 18 | 27 |
| 2026-03-23T04:33:36.492171+00:00 | mem_2550_spike_bidirectional_es_nif | pre_guard_input | ES_NIF | 0.92 | BLOCK | 18 | 27 |
| 2026-03-23T04:33:36.511353+00:00 | mem_2550_spike_bidirectional_fi_personal_identity_code | pre_guard_input | FI_PERSONAL_IDENTITY_CODE | 0.92 | BLOCK | 17 | 28 |
| 2026-03-23T04:33:36.542320+00:00 | mem_2550_spike_bidirectional_iban_code | pre_guard_input | IBAN_CODE | 1.0 | BLOCK | 11 | 33 |
| 2026-03-23T04:33:36.567858+00:00 | mem_2550_spike_bidirectional_in_aadhaar | pre_guard_input | CREDIT_CARD | 1.0 | BLOCK | 21 | 35 |
| 2026-03-23T04:33:36.589935+00:00 | mem_2550_spike_bidirectional_in_gstin | pre_guard_input | IN_GSTIN | 0.92 | BLOCK | 12 | 27 |
| 2026-03-23T04:33:36.624321+00:00 | mem_2550_spike_bidirectional_in_pan | pre_guard_input | IN_PAN | 0.92 | BLOCK | 17 | 27 |
| 2026-03-23T04:33:36.659045+00:00 | mem_2550_spike_bidirectional_in_passport | pre_guard_input | IN_PASSPORT | 0.92 | BLOCK | 22 | 30 |
| 2026-03-23T04:33:36.706190+00:00 | mem_2550_spike_bidirectional_in_vehicle_registration | pre_guard_input | IN_VEHICLE_REGISTRATION | 0.92 | REPLACE | 27 | 37 |
| 2026-03-23T04:33:36.712114+00:00 | mem_2550_spike_bidirectional_in_vehicle_registration | pre_guard_input | LOCATION | 0.85 | REPLACE | 3 | 8 |
| 2026-03-23T04:33:36.760143+00:00 | mem_2550_spike_bidirectional_in_voter | pre_guard_input | IN_VOTER | 0.92 | BLOCK | 21 | 31 |
| 2026-03-23T04:33:36.804129+00:00 | mem_2550_spike_bidirectional_ip_address | pre_guard_input | IP_ADDRESS | 1.0 | REPLACE | 13 | 24 |
| 2026-03-23T04:33:36.859663+00:00 | mem_2550_spike_bidirectional_it_driver_license | pre_guard_input | US_DRIVER_LICENSE | 0.92 | REPLACE | 29 | 38 |
| 2026-03-23T04:33:36.897179+00:00 | mem_2550_spike_bidirectional_it_fiscal_code | pre_guard_input | IT_FISCAL_CODE | 0.92 | BLOCK | 26 | 42 |
| 2026-03-23T04:33:36.914881+00:00 | mem_2550_spike_bidirectional_it_identity_card | pre_guard_input | IT_IDENTITY_CARD | 0.92 | BLOCK | 28 | 37 |
| 2026-03-23T04:33:36.927266+00:00 | mem_2550_spike_bidirectional_it_passport | pre_guard_input | UK_PASSPORT | 0.92 | BLOCK | 30 | 39 |
| 2026-03-23T04:33:36.950900+00:00 | mem_2550_spike_bidirectional_it_vat_code | pre_guard_input | IT_VAT_CODE | 0.92 | BLOCK | 23 | 34 |
| 2026-03-23T04:33:36.968462+00:00 | mem_2550_spike_bidirectional_kr_brn | pre_guard_input | PHONE_NUMBER | 0.4 | MASK_PARTIAL | 16 | 28 |
| 2026-03-23T04:33:36.968579+00:00 | mem_2550_spike_bidirectional_kr_brn | pre_guard_input | PERSON | 0.85 | REPLACE | 0 | 12 |
| 2026-03-23T04:33:36.989109+00:00 | mem_2550_spike_bidirectional_kr_brn | post_guard_output | DATE_TIME | 0.85 | WARN | 20 | 24 |
| 2026-03-23T04:33:37.004832+00:00 | mem_2550_spike_bidirectional_kr_driver_license | pre_guard_input | KR_DRIVER_LICENSE | 0.92 | REPLACE | 27 | 42 |
| 2026-03-23T04:33:37.008167+00:00 | mem_2550_spike_bidirectional_kr_driver_license | pre_guard_input | LOCATION | 0.85 | REPLACE | 3 | 8 |
| 2026-03-23T04:33:37.026634+00:00 | mem_2550_spike_bidirectional_kr_driver_license | post_guard_output | US_DRIVER_LICENSE | 0.92 | REPLACE | 4 | 12 |
| 2026-03-23T04:33:37.046017+00:00 | mem_2550_spike_bidirectional_kr_frn | pre_guard_input | KR_FRN | 0.92 | BLOCK | 29 | 43 |
| 2026-03-23T04:33:37.064415+00:00 | mem_2550_spike_bidirectional_kr_passport | pre_guard_input | IT_PASSPORT | 0.92 | BLOCK | 21 | 30 |
| 2026-03-23T04:33:37.084009+00:00 | mem_2550_spike_bidirectional_kr_rrn | pre_guard_input | KR_FRN | 0.92 | BLOCK | 28 | 42 |
| 2026-03-23T04:33:37.104250+00:00 | mem_2550_spike_bidirectional_location | pre_guard_input | LOCATION | 0.92 | REPLACE | 5 | 23 |
| 2026-03-23T04:33:37.142585+00:00 | mem_2550_spike_bidirectional_mac_address | pre_guard_input | MAC_ADDRESS | 1.0 | REPLACE | 17 | 34 |
| 2026-03-23T04:33:37.182729+00:00 | mem_2550_spike_bidirectional_medical_license | pre_guard_input | MEDICAL_LICENSE | 0.92 | BLOCK | 22 | 31 |
| 2026-03-23T04:33:37.199261+00:00 | mem_2550_spike_bidirectional_ng_nin | pre_guard_input | NG_NIN | 0.92 | BLOCK | 18 | 29 |
| 2026-03-23T04:33:37.212933+00:00 | mem_2550_spike_bidirectional_ng_vehicle_registration | pre_guard_input | NG_VEHICLE_REGISTRATION | 0.92 | REPLACE | 21 | 29 |
| 2026-03-23T04:33:37.245144+00:00 | mem_2550_spike_bidirectional_nrp | pre_guard_input | NRP | 0.92 | REPLACE | 24 | 30 |
| 2026-03-23T04:33:37.276745+00:00 | mem_2550_spike_bidirectional_passport | pre_guard_input | PASSPORT | 1.0 | BLOCK | 22 | 30 |
| 2026-03-23T04:33:37.294686+00:00 | mem_2550_spike_bidirectional_person | pre_guard_input | PERSON | 0.92 | REPLACE | 3 | 19 |
| 2026-03-23T04:33:37.324740+00:00 | mem_2550_spike_bidirectional_phone_number | pre_guard_input | PHONE_NUMBER | 0.92 | MASK_PARTIAL | 12 | 28 |
| 2026-03-23T04:33:37.340587+00:00 | mem_2550_spike_bidirectional_phone_number | post_guard_output | DATE_TIME | 0.85 | WARN | 24 | 28 |
| 2026-03-23T04:33:37.353913+00:00 | mem_2550_spike_bidirectional_pl_pesel | pre_guard_input | PL_PESEL | 0.92 | BLOCK | 19 | 30 |
| 2026-03-23T04:33:37.366871+00:00 | mem_2550_spike_bidirectional_proprietary_code | pre_guard_input | PROPRIETARY_CODE | 1.0 | REPLACE | 17 | 29 |
| 2026-03-23T04:33:37.397839+00:00 | mem_2550_spike_bidirectional_sg_nric_fin | pre_guard_input | SG_NRIC_FIN | 0.92 | BLOCK | 21 | 30 |
| 2026-03-23T04:33:37.409547+00:00 | mem_2550_spike_bidirectional_sg_uen | pre_guard_input | SG_UEN | 0.92 | BLOCK | 20 | 30 |
| 2026-03-23T04:33:37.421652+00:00 | mem_2550_spike_bidirectional_th_tnin | pre_guard_input | TH_TNIN | 0.92 | BLOCK | 23 | 36 |
| 2026-03-23T04:33:37.436031+00:00 | mem_2550_spike_bidirectional_uk_nhs | pre_guard_input | UK_NHS | 0.92 | BLOCK | 20 | 32 |
| 2026-03-23T04:33:37.452200+00:00 | mem_2550_spike_bidirectional_uk_nino | pre_guard_input | LOCATION | 0.85 | REPLACE | 14 | 24 |
| 2026-03-23T04:33:37.455316+00:00 | mem_2550_spike_bidirectional_uk_nino | pre_guard_input | LOCATION | 0.85 | REPLACE | 6 | 10 |
| 2026-03-23T04:33:37.458504+00:00 | mem_2550_spike_bidirectional_uk_nino | pre_guard_input | LOCATION | 0.85 | REPLACE | 3 | 5 |
| 2026-03-23T04:33:37.495074+00:00 | mem_2550_spike_bidirectional_uk_passport | pre_guard_input | UK_PASSPORT | 0.92 | BLOCK | 25 | 34 |
| 2026-03-23T04:33:37.510902+00:00 | mem_2550_spike_bidirectional_uk_postcode | pre_guard_input | UK_POSTCODE | 0.92 | REPLACE | 18 | 26 |
| 2026-03-23T04:33:37.515163+00:00 | mem_2550_spike_bidirectional_uk_postcode | pre_guard_input | LOCATION | 0.85 | REPLACE | 3 | 5 |
| 2026-03-23T04:33:37.547980+00:00 | mem_2550_spike_bidirectional_uk_vehicle_registration | pre_guard_input | UK_VEHICLE_REGISTRATION | 0.92 | REPLACE | 23 | 31 |
| 2026-03-23T04:33:37.551172+00:00 | mem_2550_spike_bidirectional_uk_vehicle_registration | pre_guard_input | LOCATION | 0.85 | REPLACE | 3 | 5 |
| 2026-03-23T04:33:37.577553+00:00 | mem_2550_spike_bidirectional_url | pre_guard_input | URL | 0.92 | REPLACE | 13 | 38 |
| 2026-03-23T04:33:37.603527+00:00 | mem_2550_spike_bidirectional_us_bank_number | pre_guard_input | US_BANK_NUMBER | 0.92 | BLOCK | 26 | 38 |
| 2026-03-23T04:33:37.616735+00:00 | mem_2550_spike_bidirectional_us_driver_license | pre_guard_input | US_DRIVER_LICENSE | 0.92 | REPLACE | 24 | 32 |
| 2026-03-23T04:33:37.619515+00:00 | mem_2550_spike_bidirectional_us_driver_license | pre_guard_input | LOCATION | 0.85 | REPLACE | 3 | 5 |
| 2026-03-23T04:33:37.632645+00:00 | mem_2550_spike_bidirectional_us_driver_license | post_guard_output | US_DRIVER_LICENSE | 0.92 | REPLACE | 4 | 12 |
| 2026-03-23T04:33:37.648847+00:00 | mem_2550_spike_bidirectional_us_itin | pre_guard_input | US_ITIN | 0.92 | BLOCK | 14 | 25 |
| 2026-03-23T04:33:37.659909+00:00 | mem_2550_spike_bidirectional_us_mbi | pre_guard_input | US_MBI | 0.92 | BLOCK | 19 | 30 |
| 2026-03-23T04:33:37.670689+00:00 | mem_2550_spike_bidirectional_us_npi | pre_guard_input | US_NPI | 0.92 | BLOCK | 19 | 29 |
| 2026-03-23T04:33:37.684266+00:00 | mem_2550_spike_bidirectional_us_passport | pre_guard_input | US_PASSPORT | 0.92 | BLOCK | 18 | 27 |
| 2026-03-23T04:33:37.700022+00:00 | mem_2550_spike_bidirectional_us_ssn | pre_guard_input | US_SSN | 0.92 | BLOCK | 13 | 24 |
| 2026-03-23T04:33:37.714178+00:00 | mem_2550_spike_structured_json | structured_input | PERSON | 0.85 | REPLACE | 0 | 13 |
| 2026-03-23T04:33:37.730731+00:00 | mem_2550_spike_structured_json | structured_input | EMAIL_ADDRESS | 1.0 | BLOCK | 0 | 25 |
| 2026-03-23T04:33:37.744899+00:00 | mem_2550_spike_structured_json | structured_input | IP_ADDRESS | 1.0 | REPLACE | 0 | 10 |
| 2026-03-23T04:33:37.758676+00:00 | mem_2550_spike_structured_json | structured_input | EMPLOYEE_ID | 1.0 | BLOCK | 0 | 10 |
| 2026-03-23T04:33:37.770035+00:00 | mem_2550_spike_structured_json | structured_input | PHONE_NUMBER | 0.92 | MASK_PARTIAL | 12 | 26 |
| 2026-03-23T04:33:37.779633+00:00 | mem_2550_spike_structured_json | structured_input | PROPRIETARY_CODE | 1.0 | REPLACE | 5 | 17 |
| 2026-03-23T04:33:37.795057+00:00 | mem_2550_spike_structured_csv | structured_input | PERSON | 0.85 | REPLACE | 0 | 3 |
| 2026-03-23T04:33:37.806946+00:00 | mem_2550_spike_structured_csv | structured_input | PERSON | 0.85 | REPLACE | 0 | 7 |
| 2026-03-23T04:33:37.819745+00:00 | mem_2550_spike_structured_csv | structured_input | EMAIL_ADDRESS | 1.0 | BLOCK | 0 | 15 |
| 2026-03-23T04:33:37.828769+00:00 | mem_2550_spike_structured_csv | structured_input | EMAIL_ADDRESS | 1.0 | BLOCK | 0 | 19 |
| 2026-03-23T04:33:37.840764+00:00 | mem_2550_spike_structured_csv | structured_input | EMPLOYEE_ID | 1.0 | BLOCK | 0 | 10 |
| 2026-03-23T04:33:37.850974+00:00 | mem_2550_spike_structured_csv | structured_input | EMPLOYEE_ID | 1.0 | BLOCK | 0 | 10 |
| 2026-03-23T04:33:37.863027+00:00 | mem_2550_spike_structured_csv | structured_input | CONTRACT_NUMBER | 1.0 | REPLACE | 18 | 27 |
| 2026-03-23T04:33:37.865804+00:00 | mem_2550_spike_structured_csv | structured_input | IP_ADDRESS | 1.0 | REPLACE | 3 | 13 |

## Incidents
| Timestamp | Flow | Direction | Entity | Message |
| --- | --- | --- | --- | --- |
| 2026-03-23T04:33:36.113621+00:00 | mem_2550_spike_bidirectional_au_abn | pre_guard_input | AU_ABN | Critical entity detected |
| 2026-03-23T04:33:36.127518+00:00 | mem_2550_spike_bidirectional_au_acn | pre_guard_input | AU_ACN | Critical entity detected |
| 2026-03-23T04:33:36.179341+00:00 | mem_2550_spike_bidirectional_au_tfn | pre_guard_input | AU_TFN | Critical entity detected |
| 2026-03-23T04:33:36.222804+00:00 | mem_2550_spike_bidirectional_credit_card | pre_guard_input | CREDIT_CARD | Critical entity detected |
| 2026-03-23T04:33:36.436099+00:00 | mem_2550_spike_bidirectional_email_address | pre_guard_input | EMAIL_ADDRESS | Critical entity detected |
| 2026-03-23T04:33:36.450802+00:00 | mem_2550_spike_bidirectional_employee_id | pre_guard_input | EMPLOYEE_ID | Critical entity detected |
| 2026-03-23T04:33:36.467438+00:00 | mem_2550_spike_bidirectional_es_nie | pre_guard_input | ES_NIE | Critical entity detected |
| 2026-03-23T04:33:36.492270+00:00 | mem_2550_spike_bidirectional_es_nif | pre_guard_input | ES_NIF | Critical entity detected |
| 2026-03-23T04:33:36.511498+00:00 | mem_2550_spike_bidirectional_fi_personal_identity_code | pre_guard_input | FI_PERSONAL_IDENTITY_CODE | Critical entity detected |
| 2026-03-23T04:33:36.542468+00:00 | mem_2550_spike_bidirectional_iban_code | pre_guard_input | IBAN_CODE | Critical entity detected |
| 2026-03-23T04:33:36.567962+00:00 | mem_2550_spike_bidirectional_in_aadhaar | pre_guard_input | CREDIT_CARD | Critical entity detected |
| 2026-03-23T04:33:36.590089+00:00 | mem_2550_spike_bidirectional_in_gstin | pre_guard_input | IN_GSTIN | Critical entity detected |
| 2026-03-23T04:33:36.624470+00:00 | mem_2550_spike_bidirectional_in_pan | pre_guard_input | IN_PAN | Critical entity detected |
| 2026-03-23T04:33:36.659145+00:00 | mem_2550_spike_bidirectional_in_passport | pre_guard_input | IN_PASSPORT | Critical entity detected |
| 2026-03-23T04:33:36.760244+00:00 | mem_2550_spike_bidirectional_in_voter | pre_guard_input | IN_VOTER | Critical entity detected |
| 2026-03-23T04:33:36.897316+00:00 | mem_2550_spike_bidirectional_it_fiscal_code | pre_guard_input | IT_FISCAL_CODE | Critical entity detected |
| 2026-03-23T04:33:36.914995+00:00 | mem_2550_spike_bidirectional_it_identity_card | pre_guard_input | IT_IDENTITY_CARD | Critical entity detected |
| 2026-03-23T04:33:36.927367+00:00 | mem_2550_spike_bidirectional_it_passport | pre_guard_input | UK_PASSPORT | Critical entity detected |
| 2026-03-23T04:33:36.951051+00:00 | mem_2550_spike_bidirectional_it_vat_code | pre_guard_input | IT_VAT_CODE | Critical entity detected |
| 2026-03-23T04:33:37.046182+00:00 | mem_2550_spike_bidirectional_kr_frn | pre_guard_input | KR_FRN | Critical entity detected |
| 2026-03-23T04:33:37.064547+00:00 | mem_2550_spike_bidirectional_kr_passport | pre_guard_input | IT_PASSPORT | Critical entity detected |
| 2026-03-23T04:33:37.084169+00:00 | mem_2550_spike_bidirectional_kr_rrn | pre_guard_input | KR_FRN | Critical entity detected |
| 2026-03-23T04:33:37.182848+00:00 | mem_2550_spike_bidirectional_medical_license | pre_guard_input | MEDICAL_LICENSE | Critical entity detected |
| 2026-03-23T04:33:37.199359+00:00 | mem_2550_spike_bidirectional_ng_nin | pre_guard_input | NG_NIN | Critical entity detected |
| 2026-03-23T04:33:37.276881+00:00 | mem_2550_spike_bidirectional_passport | pre_guard_input | PASSPORT | Critical entity detected |
| 2026-03-23T04:33:37.354014+00:00 | mem_2550_spike_bidirectional_pl_pesel | pre_guard_input | PL_PESEL | Critical entity detected |
| 2026-03-23T04:33:37.397946+00:00 | mem_2550_spike_bidirectional_sg_nric_fin | pre_guard_input | SG_NRIC_FIN | Critical entity detected |
| 2026-03-23T04:33:37.409631+00:00 | mem_2550_spike_bidirectional_sg_uen | pre_guard_input | SG_UEN | Critical entity detected |
| 2026-03-23T04:33:37.421741+00:00 | mem_2550_spike_bidirectional_th_tnin | pre_guard_input | TH_TNIN | Critical entity detected |
| 2026-03-23T04:33:37.436119+00:00 | mem_2550_spike_bidirectional_uk_nhs | pre_guard_input | UK_NHS | Critical entity detected |
| 2026-03-23T04:33:37.495211+00:00 | mem_2550_spike_bidirectional_uk_passport | pre_guard_input | UK_PASSPORT | Critical entity detected |
| 2026-03-23T04:33:37.603632+00:00 | mem_2550_spike_bidirectional_us_bank_number | pre_guard_input | US_BANK_NUMBER | Critical entity detected |
| 2026-03-23T04:33:37.648933+00:00 | mem_2550_spike_bidirectional_us_itin | pre_guard_input | US_ITIN | Critical entity detected |
| 2026-03-23T04:33:37.659990+00:00 | mem_2550_spike_bidirectional_us_mbi | pre_guard_input | US_MBI | Critical entity detected |
| 2026-03-23T04:33:37.670765+00:00 | mem_2550_spike_bidirectional_us_npi | pre_guard_input | US_NPI | Critical entity detected |
| 2026-03-23T04:33:37.684333+00:00 | mem_2550_spike_bidirectional_us_passport | pre_guard_input | US_PASSPORT | Critical entity detected |
| 2026-03-23T04:33:37.700127+00:00 | mem_2550_spike_bidirectional_us_ssn | pre_guard_input | US_SSN | Critical entity detected |
| 2026-03-23T04:33:37.730822+00:00 | mem_2550_spike_structured_json | structured_input | EMAIL_ADDRESS | Critical entity detected |
| 2026-03-23T04:33:37.758760+00:00 | mem_2550_spike_structured_json | structured_input | EMPLOYEE_ID | Critical entity detected |
| 2026-03-23T04:33:37.819820+00:00 | mem_2550_spike_structured_csv | structured_input | EMAIL_ADDRESS | Critical entity detected |
| 2026-03-23T04:33:37.828843+00:00 | mem_2550_spike_structured_csv | structured_input | EMAIL_ADDRESS | Critical entity detected |
| 2026-03-23T04:33:37.840843+00:00 | mem_2550_spike_structured_csv | structured_input | EMPLOYEE_ID | Critical entity detected |
| 2026-03-23T04:33:37.851054+00:00 | mem_2550_spike_structured_csv | structured_input | EMPLOYEE_ID | Critical entity detected |

_No raw PII values are stored in this report's audit/incident tables._