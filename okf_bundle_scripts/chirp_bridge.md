---
okf_version: "0.2"
type: Module
title: chirp_bridge
description: Small JSON boundary between NewChirp and the audited CHIRP driver tree.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Module"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T08:42:30Z"
concept_id: chirp_bridge
language: python
---

# chirp_bridge

Small JSON boundary between NewChirp and the audited CHIRP driver tree.

## Docstring

Small JSON boundary between NewChirp and the audited CHIRP driver tree.

## Relationships

| Type | Target |
|------|--------|
| related | [uvk5_firmware_from_hello](/chirp_bridge/uvk5_firmware_from_hello.md) |
| related | [radio_firmware](/chirp_bridge/radio_firmware.md) |
| related | [RadioCommunicationTrace](/chirp_bridge/RadioCommunicationTrace.md) |
| related | [_note_serial_activity](/chirp_bridge/note_serial_activity.md) |
| related | [_note_serial_state](/chirp_bridge/note_serial_state.md) |
| related | [cable_send_message](/chirp_bridge/cable_send_message.md) |
| related | [write_stall_message](/chirp_bridge/write_stall_message.md) |
| related | [start_write_watchdog](/chirp_bridge/start_write_watchdog.md) |
| related | [TracedSerial](/chirp_bridge/TracedSerial.md) |
| related | [emit_progress](/chirp_bridge/emit_progress.md) |
| related | [reported_model_choice](/chirp_bridge/reported_model_choice.md) |
| related | [bridge_error_message](/chirp_bridge/bridge_error_message.md) |
| related | [manual_send_key_for_model](/chirp_bridge/manual_send_key_for_model.md) |
| related | [status_progress](/chirp_bridge/status_progress.md) |
| related | [_load_module](/chirp_bridge/load_module.md) |
| related | [_allow_driver_specific_modes](/chirp_bridge/allow_driver_specific_modes.md) |
| related | [_is_newchirp_driver](/chirp_bridge/is_newchirp_driver.md) |
| related | [_prefer_newchirp_drivers](/chirp_bridge/prefer_newchirp_drivers.md) |
| related | [_upstream_driver_modules](/chirp_bridge/upstream_driver_modules.md) |
| related | [_web_backup_key](/chirp_bridge/web_backup_key.md) |
| related | [web_backup_class](/chirp_bridge/web_backup_class.md) |
| related | [_accept_web_backups](/chirp_bridge/accept_web_backups.md) |
| related | [_finish_loading](/chirp_bridge/finish_loading.md) |
| related | [_sandbox_port_name](/chirp_bridge/sandbox_port_name.md) |
| related | [adopt_sandbox_serial_handle](/chirp_bridge/adopt_sandbox_serial_handle.md) |
| related | [load_chirp](/chirp_bridge/load_chirp.md) |
| related | [_selectable_radio](/chirp_bridge/selectable_radio.md) |
| related | [alias_models](/chirp_bridge/alias_models.md) |
| related | [get_radio_class](/chirp_bridge/get_radio_class.md) |
| related | [live_models_by_vendor](/chirp_bridge/live_models_by_vendor.md) |
| related | [memory_json](/chirp_bridge/memory_json.md) |
| related | [external_memory_owner](/chirp_bridge/external_memory_owner.md) |
| related | [_subdevice_index](/chirp_bridge/subdevice_index.md) |
| related | [_SubdeviceExtras](/chirp_bridge/SubdeviceExtras.md) |
| related | [memory_with_extras](/chirp_bridge/memory_with_extras.md) |
| related | [list_channels](/chirp_bridge/list_channels.md) |
| related | [repair_uninitialized_extras](/chirp_bridge/repair_uninitialized_extras.md) |
| related | [set_memory_with_extras](/chirp_bridge/set_memory_with_extras.md) |
| related | [erase_memory_with_extras](/chirp_bridge/erase_memory_with_extras.md) |
| related | [extra_fields_json](/chirp_bridge/extra_fields_json.md) |
| related | [extra_field_doc](/chirp_bridge/extra_field_doc.md) |
| related | [features_json](/chirp_bridge/features_json.md) |
| related | [setting_doc](/chirp_bridge/setting_doc.md) |
| related | [setting_value_json](/chirp_bridge/setting_value_json.md) |
| related | [settings_tree_json](/chirp_bridge/settings_tree_json.md) |
| related | [coerce_setting_value](/chirp_bridge/coerce_setting_value.md) |
| related | [_keep_list_index](/chirp_bridge/keep_list_index.md) |
| related | [preserve_unloadable_settings](/chirp_bridge/preserve_unloadable_settings.md) |
| related | [apply_setting_changes](/chirp_bridge/apply_setting_changes.md) |
| related | [_valid_ctcss](/chirp_bridge/valid_ctcss.md) |
| related | [_tone_in_use](/chirp_bridge/tone_in_use.md) |
| related | [match_power_level](/chirp_bridge/match_power_level.md) |
| related | [apply_json](/chirp_bridge/apply_json.md) |
| related | [nearest_programmable_frequency](/chirp_bridge/nearest_programmable_frequency.md) |
| related | [channel_validation_message](/chirp_bridge/channel_validation_message.md) |
| related | [fit_tuning_step](/chirp_bridge/fit_tuning_step.md) |
| related | [normalize_upload_memory](/chirp_bridge/normalize_upload_memory.md) |
| related | [memory_with_new_extras](/chirp_bridge/memory_with_new_extras.md) |
| related | [prepare_upload_channels](/chirp_bridge/prepare_upload_channels.md) |
| related | [serial_read_timeout](/chirp_bridge/serial_read_timeout.md) |
| related | [open_serial](/chirp_bridge/open_serial.md) |
| related | [live_refusal_message](/chirp_bridge/live_refusal_message.md) |
| related | [headless_live_adapter](/chirp_bridge/headless_live_adapter.md) |
| related | [live_snapshot_radio](/chirp_bridge/live_snapshot_radio.md) |
| related | [live_memory_matches](/chirp_bridge/live_memory_matches.md) |
| related | [_live_reread](/chirp_bridge/live_reread.md) |
| related | [_live_readback](/chirp_bridge/live_readback.md) |
| related | [verify_live_write](/chirp_bridge/verify_live_write.md) |
| related | [live_channel_context](/chirp_bridge/live_channel_context.md) |
| related | [radio_for](/chirp_bridge/radio_for.md) |
| related | [download_decode_error_message](/chirp_bridge/download_decode_error_message.md) |
| related | [manual_send_key](/chirp_bridge/manual_send_key.md) |
| related | [manual_send_ready_message](/chirp_bridge/manual_send_ready_message.md) |
| related | [emit_read_ready](/chirp_bridge/emit_read_ready.md) |
| related | [radio_from_image](/chirp_bridge/radio_from_image.md) |
| related | [apply_channel_edits](/chirp_bridge/apply_channel_edits.md) |
| related | [save_image_copy](/chirp_bridge/save_image_copy.md) |
| related | [channel_context](/chirp_bridge/channel_context.md) |
| related | [channel_radio_for](/chirp_bridge/channel_radio_for.md) |
| related | [_mapping_index_key](/chirp_bridge/mapping_index_key.md) |
| related | [display_mapping_name](/chirp_bridge/display_mapping_name.md) |
| related | [mapping_payload](/chirp_bridge/mapping_payload.md) |
| related | [mapping_model_allows_multiple](/chirp_bridge/mapping_model_allows_multiple.md) |
| related | [_mapping_models_by_index](/chirp_bridge/mapping_models_by_index.md) |
| related | [_mapping_entries_by_index](/chirp_bridge/mapping_entries_by_index.md) |
| related | [_recreate_empty_zones_before](/chirp_bridge/recreate_empty_zones_before.md) |
| related | [drop_skipped_from_mappings](/chirp_bridge/drop_skipped_from_mappings.md) |
| related | [apply_mapping_payload](/chirp_bridge/apply_mapping_payload.md) |
| related | [fetch_repeaterbook_search](/chirp_bridge/fetch_repeaterbook_search.md) |
| related | [repeaterbook_tone](/chirp_bridge/repeaterbook_tone.md) |
| related | [repeaterbook_item_to_channel](/chirp_bridge/repeaterbook_item_to_channel.md) |
| related | [repeaterbook_api_tone](/chirp_bridge/repeaterbook_api_tone.md) |
| related | [repeaterbook_api_result_to_channel](/chirp_bridge/repeaterbook_api_result_to_channel.md) |
| related | [zip_lookup_cache_path](/chirp_bridge/zip_lookup_cache_path.md) |
| related | [resolve_us_zip_code](/chirp_bridge/resolve_us_zip_code.md) |
| related | [normalize_repeaterbook_query](/chirp_bridge/normalize_repeaterbook_query.md) |
| related | [search_repeaterbook](/chirp_bridge/search_repeaterbook.md) |
| related | [has_global_settings](/chirp_bridge/has_global_settings.md) |
| related | [settings_payload](/chirp_bridge/settings_payload.md) |
| related | [main](/chirp_bridge/main.md) |
