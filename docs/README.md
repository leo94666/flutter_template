# template Flutter App: i18n, Flavors, and Resources

## Internationalization (i18n)
- Uses Flutter `flutter_localizations` and `intl` with ARB files under `lib/l10n/`.
- Configure via `l10n.yaml`.
- Edit `lib/l10n/app_en.arb` and `lib/l10n/app_zh.arb` to add strings.
- Generate code: `flutter gen-l10n`.
- App wires delegates and supports locales `en` and `zh`.

## Flavors (multi-channel)
- Android flavors defined in `android/app/build.gradle.kts` with dimension `store`:
  - `main`, `xiaomi`, `huawei`, `oppo`, `vivo`, `google`.
- Per-flavor entrypoints:
  - `lib/flavors/main_<flavor>.dart` (e.g., `lib/flavors/main_xiaomi.dart`).
- Central config: `lib/flavors/config.dart` with API endpoint and App ID per flavor.
- App label overridden per flavor via `resValue("string", "app_name", ...)`.
- Launch examples:
  - Web: `flutter run -d chrome -t lib/flavors/main_main.dart`
  - Android (example): `flutter run --flavor xiaomi -t lib/flavors/main_xiaomi.dart`

## Resources
- Common assets: `assets/common/`
- Flavor-specific assets: `assets/flavors/<flavor>/`
- Add WebP images for size savings when available.
- Use Material Icons (vector) preferentially.
- Lazy/on-demand loading: use `ResourceManager.loadOnDemand` and UI triggers.
- Preload critical assets: `ResourceManager.preloadCriticalAssets(context)`.

## Performance
- Android release optimizations: `minifyEnabled` + `shrinkResources` with ProGuard.
- Consider split APKs and ABI splits for size reduction.
- Use `--tree-shake-icons` (default) to minimize icon set.
- Aim for smooth UI (60fps) and cache/preload assets.

## Structure
- `lib/l10n/` ARB files and generated localization `.dart`.
- `lib/flavors/` flavor config and entrypoints.
- `lib/common/` shared components/utilities.
- `assets/common/` and `assets/flavors/` for resources.

## Notes
- iOS flavor schemes should be added in Xcode: create configurations and schemes matching the flavor names, then map bundle identifiers accordingly.
- App icons and splash screens can be overridden per flavor via `android/app/src/<flavor>/res/` and iOS asset catalogs per scheme.
