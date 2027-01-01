import '../l10n/l10n.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';

const String _allVendors = 'All manufacturers';
const String _recentVendors = 'Recent';
const int _maxRecentModels = 8;
final RegExp _querySeparators = RegExp(r'[\s_-]+');
final RegExp _queryTerms = RegExp(r'\s+');
const Map<String, String> _modelPickerHints = {
  'Baofeng_UV-5R_Mini': 'General-purpose profile; used for the Baofeng 5 Mini',
  'Baofeng_UV-5G_Mini': 'GMRS-only profile; channels 1-30 are frequency-locked',
  'Baofeng_UV-25Plus': 'Also sold as UV-25 Pro; not the older UV-25',
  'Baofeng_AR-152Pro':
      'Also sold by Abbree; not the original AR-152 (use UV-5R)',
  'Baofeng_UV-29Pro': "Uses Baofeng's UV-28 Plus compatibility profile",
  'Wouxun_KG-UV9GX': 'Also for the KG-UV9GX Plus (KG-UV9GX+); USB cable',
  'Quansheng_UV-K1_F4HWN_6.3':
      'Also for F4HWN 7.0 firmware (same memory layout)',
  'Baofeng_UV-32_WaveX':
      'For UV-32 radios running WaveX 9 firmware (wavexradio.com)',
  'Baofeng_DM-32UV_WaveX':
      'For DM-32 radios running WaveX 1.7 or 1.8 firmware (wavexradio.com)',
  'Baofeng_DM-32UV_OpenDMR':
      'For DM-32 radios running OpenDMR firmware (github.com/va3bpf/OpenDMR)',
  'Baofeng_UV-5R_Mini_WaveX':
      'For UV-5R Mini radios running WaveX firmware (wavexradio.com); zones included',
  'Baofeng_UV-5R_Mini_Open_FW':
      'For UV-5R Mini radios running Open UV-5R Mini firmware; zones included',
  'Quansheng_UV-K5_IJV_N3':
      'For IJV custom firmware VN3.x (radio reports V-N3.xx); read-only',
  'QYT_KT-780_Plus_VHF': '256-channel VHF model; read-only for now',
  'QYT_KT-780_Plus_UHF': '200-channel UHF model; read-only for now',
  'Quansheng_UV-K10_Pro':
      '999-channel APRS model; channel writing is experimental',
  'Moonraker_Metis': 'QYT KT-5000-based mini mobile; read-only for now',
};

/// Manufacturer model names for CHIRP driver IDs whose model part differs.
///
/// CHIRP IDs (for example `Alinco_DR735T`) stay the internal key: image files
/// and the bridge depend on them. Only what people read uses these names.
/// Add an entry only when the manufacturer's own name is verified.
const Map<String, String> officialRadioModelNames = {
  'Alinco_DJ175': 'Alinco DJ-175',
  'Alinco_DJ596': 'Alinco DJ-596',
  'Alinco_DR03T': 'Alinco DR-03T',
  'Alinco_DR06T': 'Alinco DR-06T',
  'Alinco_DR135T': 'Alinco DR-135T',
  'Alinco_DR235T': 'Alinco DR-235T',
  'Alinco_DR435T': 'Alinco DR-435T',
  'Alinco_DR735T': 'Alinco DR-735T',
  'AnyTone_778UV': 'AnyTone AT-778UV',
  'AnyTone_778UV_VOX': 'AnyTone AT-778UV VOX',
  'AnyTone_779UV': 'AnyTone AT-779UV',
  'Baofeng_UV-25Plus': 'Baofeng UV-25 Plus',
  'Baofeng_AR-152Pro': 'Baofeng AR-152 Pro',
  'Baofeng_UV-32_WaveX': 'Baofeng UV-32 (WaveX)',
  'Baofeng_DM-32UV_WaveX': 'Baofeng DM-32UV (WaveX)',
  'Baofeng_DM-32UV_OpenDMR': 'Baofeng DM-32UV (OpenDMR)',
  'Baofeng_UV-5R_Mini_Open_FW': 'Baofeng UV-5R Mini (Open FW)',
  'Baofeng_UV-5R_Mini_WaveX': 'Baofeng UV-5R Mini (WaveX)',
};

/// Name shown to people: the manufacturer's official spelling (e.g. "DR-735T")
/// when known, otherwise the CHIRP id with underscores as spaces.
String displayRadioModelName(String model) =>
    officialRadioModelNames[model] ?? model.replaceAll('_', ' ');

/// Everything the picker search matches against: official name, CHIRP spelling,
/// vendor and any hint words.
String _modelSearchText(String model, String vendor) {
  final hint = _modelPickerHints[model];
  // Keep the CHIRP spelling searchable alongside the official name.
  return [
    displayRadioModelName(model),
    model.replaceAll('_', ' '),
    vendor,
    ?hint,
  ].join(' ');
}

String _vendorSlug(String vendor) => vendor.replaceAll(' ', '_');

/// Model name without the vendor prefix, for rows listed under that vendor.
String _modelNameWithinVendor(String model, String vendor) {
  final official = officialRadioModelNames[model];
  if (official != null && official.startsWith('$vendor ')) {
    return official.substring(vendor.length + 1);
  }
  final prefix = '${_vendorSlug(vendor)}_';
  return model.startsWith(prefix)
      ? displayRadioModelName(model.substring(prefix.length))
      : displayRadioModelName(model);
}

class _VendorModels {
  const _VendorModels(this.vendor, this.models);

  final String vendor;
  final List<String> models;
}

/// Groups models by vendor (from CHIRP's vendor list when available), sorted.
List<_VendorModels> _groupModels(
  List<String> models,
  Map<String, List<String>> vendorModels,
) {
  final available = models.toSet();
  if (vendorModels.isNotEmpty) {
    final groups = <_VendorModels>[];
    final grouped = <String>{};
    for (final entry in vendorModels.entries) {
      final groupedModels =
          entry.value.where(available.contains).toSet().toList()..sort();
      if (groupedModels.isEmpty) continue;
      groups.add(_VendorModels(entry.key, groupedModels));
      grouped.addAll(groupedModels);
    }
    final remaining = available.difference(grouped).toList()..sort();
    if (remaining.isNotEmpty) {
      groups.add(_VendorModels('Other', remaining));
    }
    groups.sort(
      (a, b) => a.vendor.toLowerCase().compareTo(b.vendor.toLowerCase()),
    );
    return groups;
  }

  final inferred = <String, List<String>>{};
  for (final model in models) {
    final separator = model.indexOf('_');
    final vendor = separator < 0 ? 'Other' : model.substring(0, separator);
    inferred.putIfAbsent(vendor, () => []).add(model);
  }
  final groups = [
    for (final entry in inferred.entries)
      _VendorModels(
        entry.key.replaceAll('_', ' '),
        entry.value.toList()..sort(),
      ),
  ]..sort((a, b) => a.vendor.toLowerCase().compareTo(b.vendor.toLowerCase()));
  return groups;
}

class RadioModelPicker extends StatefulWidget {
  const RadioModelPicker({
    super.key,
    required this.models,
    required this.selectedModel,
    required this.onSelected,
    this.vendorModels = const {},
    this.enabled = true,
  });

  final List<String> models;
  final Map<String, List<String>> vendorModels;
  final String? selectedModel;
  final ValueChanged<String> onSelected;
  final bool enabled;

  @override
  State<RadioModelPicker> createState() => _RadioModelPickerState();
}

class _RadioModelPickerState extends State<RadioModelPicker> {
  final List<String> _recentModels = [];

  /// Adds the initially selected model to the recent list.
  @override
  void initState() {
    super.initState();
    _remember(widget.selectedModel);
  }

  /// Adds a newly selected model to the recent list.
  @override
  void didUpdateWidget(RadioModelPicker oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.selectedModel != widget.selectedModel) {
      _remember(widget.selectedModel);
    }
  }

  /// Moves [model] to the front of the recent list, keeping at most [_maxRecentModels].
  void _remember(String? model) {
    if (model == null || model.isEmpty) return;
    _recentModels
      ..remove(model)
      ..insert(0, model);
    if (_recentModels.length > _maxRecentModels) {
      _recentModels.removeRange(_maxRecentModels, _recentModels.length);
    }
  }

  /// Opens the full model catalog dialog and reports the choice.
  Future<void> _openPicker() async {
    final selected = await showDialog<String>(
      context: context,
      barrierDismissible: false,
      builder: (context) => _RadioModelDialog(
        models: widget.models,
        vendorModels: widget.vendorModels,
        selectedModel: widget.selectedModel,
        recentModels: List.unmodifiable(_recentModels),
      ),
    );
    if (selected == null || !mounted) return;
    setState(() => _remember(selected));
    widget.onSelected(selected);
  }

  /// Button showing the selected model; opens the catalog when clicked.
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final selectedModel = widget.selectedModel;
    return Semantics(
      button: true,
      label: selectedModel == null
          ? context.l10n.pickerSemanticsChoose
          : context.l10n.pickerSemanticsSelected(
              displayRadioModelName(selectedModel),
            ),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          key: const ValueKey('radio-model-picker-field'),
          borderRadius: BorderRadius.circular(8),
          onTap: widget.enabled ? _openPicker : null,
          child: InputDecorator(
            isEmpty: selectedModel == null,
            decoration: InputDecoration(
              labelText: context.l10n.pickerLabel,
              hintText: selectedModel == null
                  ? context.l10n.pickerHint(widget.models.length)
                  : null,
              contentPadding: const EdgeInsets.symmetric(
                horizontal: 12,
                vertical: 16,
              ),
              prefixIcon: const Icon(Icons.settings_input_antenna),
              suffixIcon: const Icon(Icons.arrow_drop_down),
              enabled: widget.enabled,
            ),
            child: selectedModel == null
                ? const SizedBox.shrink()
                : Text(
                    displayRadioModelName(selectedModel),
                    key: const ValueKey('radio-model-picker-selection'),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: theme.textTheme.titleMedium,
                  ),
          ),
        ),
      ),
    );
  }
}

class _RadioModelDialog extends StatefulWidget {
  const _RadioModelDialog({
    required this.models,
    required this.vendorModels,
    required this.selectedModel,
    required this.recentModels,
  });

  final List<String> models;
  final Map<String, List<String>> vendorModels;
  final String? selectedModel;
  final List<String> recentModels;

  @override
  State<_RadioModelDialog> createState() => _RadioModelDialogState();
}

class _RadioModelDialogState extends State<_RadioModelDialog> {
  late final TextEditingController _searchController;
  late final FocusNode _searchFocus;
  late final List<_VendorModels> _groups;
  String? _vendor;
  String? _cachedQuery;
  String? _cachedVendor;
  List<_VendorModels>? _cachedGroups;

  /// Sets up search, groups the catalog and opens on the selected model's vendor.
  @override
  void initState() {
    super.initState();
    _searchController = TextEditingController();
    _searchFocus = FocusNode(debugLabel: 'Radio model catalog search');
    _groups = _groupModels(widget.models, widget.vendorModels);
    _vendor = _groups
        .where((group) => group.models.contains(widget.selectedModel))
        .map((group) => group.vendor)
        .firstOrNull;
  }

  /// Releases the search field's controller and focus node.
  @override
  void dispose() {
    _searchController.dispose();
    _searchFocus.dispose();
    super.dispose();
  }

  /// Groups to show for the current search text and vendor filter (cached while
  /// neither changes, so typing stays fast on the large catalog).
  List<_VendorModels> _matchingGroups() {
    final query = _searchController.text.trim().toLowerCase();
    if (_cachedGroups != null &&
        _cachedQuery == query &&
        _cachedVendor == _vendor) {
      return _cachedGroups!;
    }

    final compactQuery = query.replaceAll(_querySeparators, '');
    final terms = query
        .split(_queryTerms)
        .where((term) => term.isNotEmpty)
        .toList(growable: false);

    Iterable<_VendorModels> source;
    if (query.isNotEmpty) {
      source = _groups;
    } else if (_vendor == _recentVendors) {
      final recentSet = widget.recentModels.toSet();
      source = [
        _VendorModels(
          _recentVendors,
          widget.recentModels.where(recentSet.contains).toList(),
        ),
      ];
    } else if (_vendor != null && _vendor != _allVendors) {
      source = _groups.where((group) => group.vendor == _vendor);
    } else {
      source = _groups;
    }

    if (query.isEmpty) {
      return _cacheGroups(query, source.toList(growable: false));
    }

    final matches = <_VendorModels>[];
    for (final group in source) {
      final models = group.models
          .where((model) {
            final haystack = _modelSearchText(
              model,
              group.vendor,
            ).toLowerCase();
            final compact = haystack.replaceAll(_querySeparators, '');
            return haystack.contains(query) ||
                terms.every(haystack.contains) ||
                (compactQuery.isNotEmpty && compact.contains(compactQuery));
          })
          .toList(growable: false);
      if (models.isNotEmpty) {
        matches.add(_VendorModels(group.vendor, models));
      }
    }
    return _cacheGroups(query, matches);
  }

  /// Stores [groups] as the cached result for [query] and the current vendor.
  List<_VendorModels> _cacheGroups(String query, List<_VendorModels> groups) {
    _cachedQuery = query;
    _cachedVendor = _vendor;
    _cachedGroups = groups;
    return groups;
  }

  /// Filters the catalog to one vendor (null = all) and clears the search.
  void _selectVendor(String? vendor) {
    setState(() {
      _vendor = vendor;
      _searchController.clear();
    });
    _searchFocus.requestFocus();
  }

  /// Enter in the search box picks the first matching model.
  void _submitSearch() {
    final matches = _matchingGroups();
    if (matches.isEmpty || matches.first.models.isEmpty) return;
    Navigator.pop(context, matches.first.models.first);
  }

  /// Catalog dialog: vendor list, search box and the matching models.
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final groups = _matchingGroups();
    final resultCount = groups.fold<int>(
      0,
      (total, group) => total + group.models.length,
    );
    return Dialog(
      key: const ValueKey('radio-model-picker-dialog'),
      insetPadding: const EdgeInsets.all(24),
      clipBehavior: Clip.antiAlias,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 920, maxHeight: 680),
        child: SizedBox(
          width: 900,
          height: 640,
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(24, 20, 16, 14),
                child: Row(
                  children: [
                    const Icon(Icons.settings_input_antenna, size: 28),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            context.l10n.pickerTitle,
                            style: theme.textTheme.headlineSmall?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          const SizedBox(height: 3),
                          Text(
                            context.l10n.pickerSubtitle,
                            style: theme.textTheme.bodyMedium?.copyWith(
                              color: theme.colorScheme.onSurfaceVariant,
                            ),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      tooltip: context.l10n.close,
                      onPressed: () => Navigator.pop(context),
                      icon: const Icon(Icons.close),
                    ),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(24, 0, 24, 16),
                child: TextField(
                  key: const ValueKey('radio-model-search'),
                  controller: _searchController,
                  focusNode: _searchFocus,
                  autofocus: true,
                  onChanged: (_) => setState(() {}),
                  onSubmitted: (_) => _submitSearch(),
                  decoration: InputDecoration(
                    hintText: context.l10n.pickerSearchHint,
                    prefixIcon: const Icon(Icons.search),
                    suffixIcon: _searchController.text.isEmpty
                        ? null
                        : IconButton(
                            tooltip: context.l10n.clearSearch,
                            onPressed: () {
                              _searchController.clear();
                              setState(() {});
                            },
                            icon: const Icon(Icons.clear),
                          ),
                  ),
                ),
              ),
              const Divider(height: 1),
              Expanded(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    SizedBox(
                      width: 224,
                      child: Material(
                        color: theme.colorScheme.surfaceContainerLow,
                        child: ListView(
                          padding: const EdgeInsets.symmetric(vertical: 10),
                          children: [
                            if (widget.recentModels.isNotEmpty)
                              _VendorChoice(
                                key: const ValueKey(
                                  'radio-model-vendor-recent',
                                ),
                                label: context.l10n.pickerRecent,
                                count: widget.recentModels.length,
                                selected: _vendor == _recentVendors,
                                onTap: () => _selectVendor(_recentVendors),
                              ),
                            _VendorChoice(
                              key: const ValueKey('radio-model-vendor-all'),
                              label: context.l10n.pickerAllVendors,
                              count: widget.models.length,
                              selected:
                                  _vendor == null || _vendor == _allVendors,
                              onTap: () => _selectVendor(null),
                            ),
                            const Padding(
                              padding: EdgeInsets.fromLTRB(18, 14, 18, 6),
                              child: Divider(),
                            ),
                            for (final group in _groups)
                              _VendorChoice(
                                key: ValueKey(
                                  'radio-model-vendor-${group.vendor}',
                                ),
                                label: group.vendor,
                                count: group.models.length,
                                selected: _vendor == group.vendor,
                                onTap: () => _selectVendor(group.vendor),
                              ),
                          ],
                        ),
                      ),
                    ),
                    const VerticalDivider(width: 1),
                    Expanded(
                      child: groups.isEmpty
                          ? Center(
                              child: Text(
                                context.l10n.pickerNoMatch,
                                style: theme.textTheme.bodyLarge,
                              ),
                            )
                          : _ModelResultsList(
                              groups: groups,
                              selectedModel: widget.selectedModel,
                              onSelected: (model) =>
                                  Navigator.pop(context, model),
                            ),
                    ),
                  ],
                ),
              ),
              const Divider(height: 1),
              Padding(
                padding: const EdgeInsets.fromLTRB(24, 12, 16, 12),
                child: Row(
                  children: [
                    Text(
                      context.l10n.pickerCount(resultCount),
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                    const Spacer(),
                    TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: Text(context.l10n.cancel),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _VendorChoice extends StatelessWidget {
  const _VendorChoice({
    super.key,
    required this.label,
    required this.count,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final int count;
  final bool selected;
  final VoidCallback onTap;

  /// One vendor row in the vendor list.
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 1),
      child: ListTile(
        dense: true,
        selected: selected,
        selectedTileColor: theme.colorScheme.primary.withValues(alpha: 0.12),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        onTap: onTap,
        title: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis),
        trailing: Text(
          '$count',
          style: theme.textTheme.labelMedium?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
      ),
    );
  }
}

class _ModelResultsList extends StatefulWidget {
  const _ModelResultsList({
    required this.groups,
    required this.selectedModel,
    required this.onSelected,
  });

  final List<_VendorModels> groups;
  final String? selectedModel;
  final ValueChanged<String> onSelected;

  @override
  State<_ModelResultsList> createState() => _ModelResultsListState();
}

class _ModelResultsListState extends State<_ModelResultsList> {
  final ScrollController _scrollController = ScrollController();

  /// Releases the list's scroll controller.
  @override
  void dispose() {
    _scrollController.dispose();
    super.dispose();
  }

  /// Scrolling list of models with a heading per vendor.
  @override
  Widget build(BuildContext context) {
    final rows = <Object>[];
    for (final group in widget.groups) {
      if (group.vendor != _recentVendors) {
        rows.add(_VendorHeading(group.vendor));
      }
      rows.addAll(
        group.models.map(
          (model) => _ModelEntry(model: model, vendor: group.vendor),
        ),
      );
    }
    return Scrollbar(
      controller: _scrollController,
      child: ListView.builder(
        key: const ValueKey('radio-model-results-list'),
        controller: _scrollController,
        primary: false,
        padding: const EdgeInsets.symmetric(vertical: 8),
        itemCount: rows.length,
        scrollCacheExtent: const ScrollCacheExtent.pixels(480),
        addAutomaticKeepAlives: false,
        itemBuilder: (context, index) {
          final row = rows[index];
          if (row is _VendorHeading) {
            return _SectionHeader(label: row.label);
          }
          final entry = row as _ModelEntry;
          return _ModelChoice(
            key: ValueKey('radio-model-option-${entry.model}'),
            model: entry.model,
            vendor: entry.vendor,
            selected: entry.model == widget.selectedModel,
            onTap: () => widget.onSelected(entry.model),
          );
        },
      ),
    );
  }
}

class _VendorHeading {
  const _VendorHeading(this.label);

  final String label;
}

class _ModelEntry {
  const _ModelEntry({required this.model, required this.vendor});

  final String model;
  final String vendor;
}

class _SectionHeader extends StatelessWidget {
  const _SectionHeader({required this.label});

  final String label;

  /// Vendor heading ("RECENT" for the recent-models group).
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(22, 16, 22, 6),
      child: Text(
        (label == _recentVendors ? context.l10n.pickerRecent : label)
            .toUpperCase(),
        style: theme.textTheme.labelSmall?.copyWith(
          color: theme.colorScheme.primary,
          fontWeight: FontWeight.w800,
          letterSpacing: 1.1,
        ),
      ),
    );
  }
}

class _ModelChoice extends StatelessWidget {
  const _ModelChoice({
    super.key,
    required this.model,
    required this.vendor,
    required this.selected,
    required this.onTap,
  });

  final String model;
  final String vendor;
  final bool selected;
  final VoidCallback onTap;

  /// One model row: model name plus any hint text.
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final modelName = vendor == _recentVendors
        ? displayRadioModelName(model)
        : _modelNameWithinVendor(model, vendor);
    final hint = _modelPickerHints[model];
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 2),
      child: ListTile(
        selected: selected,
        selectedTileColor: theme.colorScheme.primary.withValues(alpha: 0.1),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(9)),
        onTap: onTap,
        leading: Icon(
          selected ? Icons.check_circle : Icons.radio_outlined,
          color: selected
              ? theme.colorScheme.primary
              : theme.colorScheme.onSurfaceVariant,
        ),
        title: Text(modelName),
        subtitle: Text(
          hint == null ? vendor : '$vendor · $hint',
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
        trailing: selected
            ? Text(
                context.l10n.selected,
                style: theme.textTheme.labelMedium?.copyWith(
                  color: theme.colorScheme.primary,
                  fontWeight: FontWeight.w700,
                ),
              )
            : null,
      ),
    );
  }
}
