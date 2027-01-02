---
description: 'Top-level OKF summary: 340 concepts across 16 domains and 16 modules'
git_branch: main
git_repo: newchirp
okf_version: '0.2'
timestamp: '2027-01-02T08:42:32Z'
title: okf_bundle_scripts — Knowledge Summary
type: Index
---

# okf_bundle_scripts — Knowledge Summary

> OKF v0.2 bundle | 340 concepts | 16 domains | 16 modules

## Stats

| Type | Count |
|------|-------|
| Function | 305 |
| Class | 19 |
| Module | 16 |

| Language | Concepts |
|----------|----------|
| python | 340 |

## Domain Map

Use these links to navigate the bundle or prime an AI agent with focused context.

### [build_macos_dmg.py](build_macos_dmg.py/index.md) — 4 concepts

- [build_macos_dmg](build_macos_dmg/index.md) (4 concepts) — Build a styled NewChirp macOS DMG with a drag-to-Applications window.

### [check_bundle_drivers.py](check_bundle_drivers.py/index.md) — 3 concepts

- [check_bundle_drivers](check_bundle_drivers/index.md) (3 concepts) — Release gate: NewChirp drivers in a built app take precedence over CHIRP's.

### [check_linux_release_abi.py](check_linux_release_abi.py/index.md) — 10 concepts

- [check_linux_release_abi](check_linux_release_abi/index.md) (10 concepts) — Reject Linux release payloads built against a newer desktop ABI.

### [check_private_data.py](check_private_data.py/index.md) — 4 concepts

- [check_private_data](check_private_data/index.md) (4 concepts) — Fail when private email addresses or local build paths are tracked.

### [check_website_catalog.py](check_website_catalog.py/index.md) — 13 concepts

- [check_website_catalog](check_website_catalog/index.md) (13 concepts) — Check that every radio a NewChirp driver registers is on the website list.

### [chirp_bridge.py](chirp_bridge.py/index.md) — 126 concepts

- [chirp_bridge](chirp_bridge/index.md) (126 concepts) — Small JSON boundary between NewChirp and the audited CHIRP driver tree.

### [driver_work.py](driver_work.py/index.md) — 35 concepts

- [driver_work](driver_work/index.md) (35 concepts) — Manufacturer/model work ledger for NewChirp radio support.

### [export_radio_catalog.py](export_radio_catalog.py/index.md) — 6 concepts

- [export_radio_catalog](export_radio_catalog/index.md) (6 concepts) — Export the radio model catalog from the pinned CHIRP source.

### [generate_gmrs_frs_pdf.py](generate_gmrs_frs_pdf.py/index.md) — 15 concepts

- [generate_gmrs_frs_pdf](generate_gmrs_frs_pdf/index.md) (15 concepts) — Generate a single-page color PDF for the US FRS/GMRS channel plan.

### [generate_international_frequency_pdfs.py](generate_international_frequency_pdfs.py/index.md) — 5 concepts

- [generate_international_frequency_pdfs](generate_international_frequency_pdfs/index.md) (5 concepts) — Generate one-page international frequency-reference PDFs.

### [generate_repeater_counties.py](generate_repeater_counties.py/index.md) — 6 concepts

- [generate_repeater_counties](generate_repeater_counties/index.md) (6 concepts) — Generate the bundled U.S. county-equivalent list from Census data.

### [newchirp_mass_storage.py](newchirp_mass_storage.py/index.md) — 23 concepts

- [newchirp_mass_storage](newchirp_mass_storage/index.md) (23 concepts) — Reusable raw SCSI transport and RAP framing for NewChirp radios.

### [newchirp_usb_dfu.py](newchirp_usb_dfu.py/index.md) — 28 concepts

- [newchirp_usb_dfu](newchirp_usb_dfu/index.md) (28 concepts) — Minimal libusb DFU transport used by experimental STM32 radios.

### [newchirp_usb_hid.py](newchirp_usb_hid.py/index.md) — 20 concepts

- [newchirp_usb_hid](newchirp_usb_hid/index.md) (20 concepts) — Minimal raw-report USB HID transport for HID-programmed radios.

### [newchirp_win_sandbox.py](newchirp_win_sandbox.py/index.md) — 21 concepts

- [newchirp_win_sandbox](newchirp_win_sandbox/index.md) (21 concepts) — Run the CHIRP bridge inside a Windows AppContainer for a user module.

### [upstream_review.py](upstream_review.py/index.md) — 21 concepts

- [upstream_review](upstream_review/index.md) (21 concepts) — Review upstream CHIRP changes against NewChirp's pinned commit.

## Key Concepts

Highest-value concepts across all domains (Classes and Functions with rich descriptions).

| Concept | Type | Module | Description |
|---------|------|--------|-------------|
| [adopt_sandbox_serial_handle](/chirp_bridge/adopt_sandbox_serial_handle.md) | Function | `chirp_bridge.py` | Inside the Windows module sandbox, open the port from an inh… |
| [preserve_unloadable_settings](/chirp_bridge/preserve_unloadable_settings.md) | Function | `chirp_bridge.py` | Write back settings CHIRP could not load exactly as the radi… |
| [reported_model_choice](/chirp_bridge/reported_model_choice.md) | Function | `chirp_bridge.py` | Return (vendor, model) when a driver's ID check names a sibl… |
| [live_models_by_vendor](/chirp_bridge/live_models_by_vendor.md) | Function | `chirp_bridge.py` | Return selectable serial/transport radios, excluding file-on… |
| [set_memory_with_extras](/chirp_bridge/set_memory_with_extras.md) | Function | `chirp_bridge.py` | Write a channel and persist fields CHIRP stores outside radi… |
| [_recreate_empty_zones_before](/chirp_bridge/recreate_empty_zones_before.md) | Function | `chirp_bridge.py` | Bring back the empty zones a growing list lost ahead of zone… |
| [website_catalog_from_models](/check_website_catalog/website_catalog_from_models.md) | Function | `check_website_catalog.py` | Index {vendor: [website model names]} by name and experiment… |
| [external_memory_owner](/chirp_bridge/external_memory_owner.md) | Function | `chirp_bridge.py` | Return the object that loads and stores a channel's metadata… |
| [memory_with_extras](/chirp_bridge/memory_with_extras.md) | Function | `chirp_bridge.py` | Load a channel plus CHIRP's metadata-backed fields such as c… |
| [extra_field_doc](/chirp_bridge/extra_field_doc.md) | Function | `chirp_bridge.py` | Return CHIRP's documentation or a concise fallback for commo… |
| [apply_json](/chirp_bridge/apply_json.md) | Function | `chirp_bridge.py` | Apply a channel's JSON fields to a memory; return the locked… |
| [prepare_upload_channels](/chirp_bridge/prepare_upload_channels.md) | Function | `chirp_bridge.py` | Validate and apply imported channels without touching invali… |
| [website_catalog](/check_website_catalog/website_catalog.md) | Function | `check_website_catalog.py` | Return {vendor_lower: {model name: experimental}} from the w… |
| [website_entry](/check_website_catalog/website_entry.md) | Function | `check_website_catalog.py` | Return (name, experimental) for the radio's website entry, o… |
| [HidTransport](/newchirp_usb_hid/HidTransport.md) | Class | `newchirp_usb_hid.py` | One radio HID interface: whole output reports, whole input r… |
| [environment_block](/newchirp_win_sandbox/environment_block.md) | Function | `newchirp_win_sandbox.py` | CREATE_UNICODE_ENVIRONMENT block: sorted NAME=value, NUL-sep… |
| [emit_progress](/chirp_bridge/emit_progress.md) | Function | `chirp_bridge.py` | Send structured transfer progress without touching the JSON … |
| [download_decode_error_message](/chirp_bridge/download_decode_error_message.md) | Function | `chirp_bridge.py` | Explain a post-download map failure without losing the saved… |
| [drop_skipped_from_mappings](/chirp_bridge/drop_skipped_from_mappings.md) | Function | `chirp_bridge.py` | Leave channels the radio could not take out of its banks and… |
| [child_environment](/newchirp_win_sandbox/child_environment.md) | Function | `newchirp_win_sandbox.py` | Environment for the sandboxed helper; nothing from the user'… |

## Usage with OpenCode

```bash
# Prime full context
RUN cat ./okf_bundle/SUMMARY.md

# Prime specific domain
RUN cat ./okf_bundle/build_macos_dmg.py/index.md

# Find a concept
RUN find ./okf_bundle -name '<ConceptName>.md' | xargs cat
```
