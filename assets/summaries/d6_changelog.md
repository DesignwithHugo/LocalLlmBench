# Changelog

All notable changes to Vellumark are recorded in this file. Entries are grouped by type (Added, Changed, Deprecated, Removed, Fixed, Security) and listed newest first. Vellumark follows semantic versioning for the desktop app; the plugin API has its own version number, which is mentioned in the entry that changes it. Numbers in parentheses refer to issues and pull requests in the main repository, vellumark/vellumark, where you can find the full discussion, screenshots and test files for each change.

If you are upgrading across several minor versions, read every section in between, not only the release you are moving to. Patch releases contain fixes only, unless the release notes say otherwise. Nightly builds are not covered here; see the nightly feed for those.

## [Unreleased]

### Added

- Grid overlay presets can now be saved to a team library and shared like any other style. Presets keep their column count, gutter, margin and color, and updating a preset in the library updates every document that uses it the next time the document is opened (#2588).

### Fixed

- The eyedropper no longer samples the cursor itself on some Linux compositors when the color picker is opened from the keyboard. The picker now hides the cursor for one frame before reading the screen (#2591).

## [4.6.0] - 2026-09-22

Vellumark 4.6 takes the self-hosted sync server out of beta, adds two interface languages and closes a long list of small papercuts collected during the summer triage sprint, when maintainers and volunteers went through more than 300 open issues and closed or labeled every one of them. Thanks to the 41 people who contributed code, translations, documentation or bug reports to this release, and a special thank you to the translation team for months of patient work on terminology.

### Added

- **Vellumark Relay 1.0**, a self-hosted sync server. Teams can share libraries and co-edit documents on their own infrastructure, without an account on the hosted service and without sending files to a third party. Relay ships as a single binary for Linux, Windows and macOS and as a container image, stores data in an external database server or in a single local database file, and uses the same license as the desktop app. A small team can run it on a single virtual machine with 2 GB of memory. Setup instructions, backup advice and a reverse proxy example are in the Relay guide in the documentation (#2512).
- Interface localization for Spanish and Brazilian Portuguese, contributed by the community translation team. The language can be switched in Preferences > General and takes effect immediately, without restarting the app. Keyboard shortcuts are not translated, so shortcut references in tutorials still work. If you find a string that is still in English, please report it with the "i18n" label (#2530).
- Comments can be pinned to a layer instead of a fixed canvas position. Pinned comments follow the layer when it moves or is resized, are listed under the layer in the Comments panel and are moved to the trash together with the layer if it is deleted (#2541).
- The Export panel now shows an estimated file size for raster formats before you export. The estimate updates as you change scale, quality and color profile, and is usually within 10% of the final size (#2547).
- New `vmk lint` command that checks documents for detached styles, missing fonts and unused tokens. It prints one line per problem with the page and layer path, and exits with a non-zero code when it finds anything, so it can run in continuous integration before a design handoff (#2556).

### Changed

- The experimental LAN sync option added in 4.4.0 is now hidden under Preferences > Labs > Legacy. Relay covers the same use case with proper conflict handling, and LAN sync will not receive new features. Documents shared over LAN sync keep working for now (#2513).
- Snap to pixel grid is on by default for new documents. Existing documents keep whatever setting they were saved with, so opening an old file will not move anything (#2538).
- Startup is roughly 30% faster for users with large libraries, because component thumbnails are now generated lazily the first time a library section is opened instead of all at once during launch (#2549).
- The Inspector groups stroke options (cap, join, miter limit and dash pattern) into a single collapsible section to save vertical space on small screens. The section remembers whether it was open (#2552).

### Fixed

- Text using OpenType stylistic sets lost those features when copied between documents, because the feature list was not included in the clipboard data (#2519).
- Undo after a boolean operation sometimes restored the original shapes in the wrong layer order when the shapes came from different groups (#2524).
- Prototype previews ignored the operating system's reduce motion setting and played every transition at full length (#2533).
- Arabic and Hebrew text in auto-width text boxes clipped the last glyph when the box was right-aligned (#2551).
- Library updates were offered twice when the same library was enabled in two open documents (#2555).
- Dragging a guide off the ruler while the Inspector was undocked created the guide on the wrong page (#2558).

### Known issues

- Relay does not yet support single sign-on. Accounts are created by an administrator from the Relay command line or the admin page. SSO support is being tracked in #2570.
- When the interface language is Spanish or Portuguese, a few long menu labels are cut off on Windows at 125% display scaling (#2573).

### Documentation

- New Relay guide covering installation, backups, upgrades and running behind a reverse proxy.
- The plugin tutorial was rewritten from scratch and now builds a complete "rename and number layers" plugin step by step.
- Spanish and Portuguese versions of the getting started guide.

### Internal

- Updated the bundled text shaping library to 9.1 and the image codec library to 3.4.
- The test suite now runs the visual regression tests on all three desktop platforms instead of Linux only.

### Contributors

Thanks to adebayo-o, ana-luz-r, bkovac, carmen-vd, dlindqvist, ehsan-k, fpaz, gwen-ito, hollis-m, irene-zz, jtakeda, kofi-m, lmarchetti, marisol-t, nadia-p, oskar-w, pablo-qh, rhea-n, s-okafor, tomasz-b, uma-rajan, vfontaine, wren-c, xavi-ll, yuki-s and zaid-h, plus the translation team and everyone who reported bugs during the triage sprint.

## [4.5.1] - 2026-07-30

This is a security and bug fix release. Everyone on 4.5.0 or earlier should update. No document format or plugin API changes.

### Security

- SVG import followed external entity references, so a crafted SVG file could read local files and embed their contents in the document without the user noticing. External entities and remote DTDs are now ignored during import, and the importer logs a warning when it skips one. The issue was reported privately by a community member and is tracked as advisory VMK-SA-2026-02. We are not aware of it being used against anyone (#2455).

### Fixed

- The contrast checker reported the wrong ratio for semi-transparent text placed over images. It now composites the layers underneath before measuring, which matches what a viewer actually sees (#2461).
- `vmk migrate` crashed on format v2 documents with embedded fonts larger than 16 MB. These fonts are now extracted to a folder next to the converted file (#2463).

## [4.5.0] - 2026-07-08

The headline feature in 4.5 is the built-in contrast checker, which several schools and public agencies using Vellumark asked for. This release also adds pattern fills, faster batch export from the command line and a shortcut editor. As usual, the full list follows; there is also some cleanup of old options that had been unused for a long time.

### Added

- Contrast checker. Select a text layer and the Inspector shows its contrast ratio against whatever sits underneath, with pass or fail badges for WCAG AA and AAA at the current font size and weight. A report for the whole document, sorted by severity, is available from View > Accessibility and can be exported as CSV for audits (#2388).
- Hatch and dot pattern fills with adjustable angle, spacing and stroke width. Pattern fills export as real vector geometry in SVG and PDF, so they stay sharp in print, and as rasterized tiles in PNG and JPEG (#2391).
- `vmk export` accepts a glob pattern and exports all matching documents in parallel, using one worker per CPU core by default. Use `--jobs` to change the number of workers (#2396).
- Shortcut editor in Preferences > Shortcuts. Any command can be given a new shortcut, conflicts are highlighted as you type, and shortcut sets can be exported and imported as JSON files (#2399).

### Changed

- Nested groups in the Layers panel are indented by 12 px instead of 16 px, so deep trees fit in a narrower panel (#2401).
- Holding Shift while nudging with the arrow keys now moves the selection 10 px, which is what the documentation has always said. It previously moved 8 px (#2403).
- Tooltips appear after 400 ms instead of 700 ms, and show the shortcut for the command when it has one (#2406).

### Removed

- The "Classic" icon theme. Opt-in usage statistics showed it was enabled on fewer than 1% of installs, and keeping it in sync with new icons took a lot of volunteer time (#2400).
- Format v2 documents (saved by Vellumark 2.x) can no longer be opened directly. Convert them first with `vmk migrate <file>`, which is included with the desktop app and with the standalone CLI package. Documents in format v3 and later are not affected (#2402).
- The `--legacy-fonts` startup flag, which has had no effect since 4.0 (#2407).

### Fixed

- Corner radius values were rounded to whole pixels when pasted into the Inspector (#2379).
- The Find and Replace dialog skipped text layers inside locked groups even when "Include locked layers" was checked (#2384).
- Exporting a frame with a drop shadow to PDF cropped the shadow on the right and bottom edges (#2394).

### Known issues

- The contrast checker cannot measure text placed over video placeholders or over layers with blend modes other than Normal. It shows "Not measured" in those cases (#2412).
- Very fine hatch patterns (spacing under 1 px) can show moire on screen at low zoom. Exports are not affected (#2415).

### Documentation

- New accessibility chapter explaining how the contrast checker measures ratios and how to read the document report.
- The CLI reference now lists every `vmk` command with examples.

### Internal

- Release builds are now reproducible on Linux; checksums are published with every release.
- Moved the shortcut definitions out of the code into a JSON file, which made the shortcut editor possible.

### Contributors

Thanks to ana-luz-r, bkovac, carmen-vd, dlindqvist, fpaz, gwen-ito, irene-zz, jtakeda, lmarchetti, marisol-t, nadia-p, pablo-qh, quentin-a, s-okafor, tomasz-b and vfontaine.

## [4.4.1] - 2026-06-09

### Fixed

- LAN sync dropped the connection after the computer woke from sleep, and the shared document reopened in read-only mode until it was closed and opened again (#2331).
- Variable font sliders jumped back to the font's default values when undoing an unrelated change elsewhere in the document (#2334).
- Overlays opened from a scrolled frame appeared at the top of the frame instead of in the visible area (#2338).
- Choosing Display P3 under Export > Advanced embedded the wrong profile in JPEG files, so colors still looked like sRGB in color-managed viewers (#2341).
- The deprecation banner for format v2 documents covered the first row of the Layers panel and could not be dismissed on small screens (#2344).

## [4.4.0] - 2026-05-19

Version 4.4 adds variable font support, an experimental way to share documents over a local network and more control over prototype overlays. It also includes a few changes that came out of the feedback on 4.3, listed under Changed. Thanks to everyone who filed detailed reports with sample files; they made these decisions much easier.

### Added

- Variable font support. Axes such as weight, width, optical size and slant appear as sliders in the Text panel, and named instances defined in the font are listed in the style menu. Text styles can store axis values, so a "Heading / Semibold Condensed" style works with a single variable font file (#2271).
- Experimental LAN sync. Two or more Vellumark installs on the same local network can open and edit a shared document without an account. Enable it in Preferences > Labs. There is no conflict resolution yet, so the last change wins; keep backups of anything important (#2285).
- Prototype links can open a frame as an overlay, with a configurable backdrop color and opacity and a choice of dismiss behavior: click outside, a button inside the overlay, or a timeout (#2290).

### Changed

- Export: the default color profile for PNG, JPEG and WebP is sRGB again. This reverts #2210 from 4.3.0, because P3 exports looked washed out or oversaturated in browsers and tools without color management, and many users only noticed after publishing. Display P3 remains available as an option under Export > Advanced (#2297).
- The removal of format v2 support, announced in 4.3.0 for this release, has been postponed to 4.5.0 after feedback from teams with large 2.x archives. Opening a v2 document still shows the deprecation banner (#2310).
- Token aliases are resolved at export time instead of when the document is opened, which makes documents with large token sets open faster (#2302).
- The minimum zoom level is now 1% (it was 2%), which helps when navigating very large canvases (#2305).

### Fixed

- Smart transitions flickered when two layers in the same frame had identical names. Vellumark now matches layers by name and position in the tree (#2266).
- Dragging a component from a library onto a frame with Flow layout placed it at the end of the frame instead of at the drop position (#2279).
- The app froze for several seconds when closing a document with more than 5,000 comments (#2288).

### Known issues

- LAN sync does not work on networks that block multicast discovery, which includes many guest and office networks. You can enter the other computer's address by hand as a workaround (#2316).
- Variable fonts with more than 8 axes show only the first 8 sliders. The remaining axes keep their default values (#2319).

### Documentation

- Added a page on color profiles that explains sRGB and Display P3, when each one makes sense and how to check exported files.
- The prototyping guide now covers overlays and smart transitions together.

### Internal

- The font loading code was split out into its own module with its own tests.
- Continuous integration now fails if a pull request adds a user-facing string without a translation key.

### Contributors

Thanks to adebayo-o, bkovac, carmen-vd, dlindqvist, ehsan-k, gwen-ito, hollis-m, jtakeda, kofi-m, lmarchetti, oskar-w, rhea-n, tomasz-b, uma-rajan and wren-c.

## [4.3.1] - 2026-03-26

### Fixed

- Smart transitions did not play in prototype previews opened in a separate window, and the preview jumped straight to the destination frame (#2231).
- Exporting to WebP with "Lossless" checked still applied lossy compression, which made files smaller than expected and blurred fine lines (#2236).
- Section labels overlapped each other when two sections were placed side by side with no gap between them (#2241).
- The Tokens panel search field lost focus after each keystroke on macOS (#2239).

## [4.3.0] - 2026-03-04

Prototyping gets a big upgrade in 4.3 with smart transitions. Exports now match what wide-gamut screens show on the canvas, and section labels make large canvases easier to navigate during reviews. We also started the long process of retiring very old file formats; see Deprecated below.

### Added

- Smart transitions in prototypes. When a link goes from one frame to another, layers with matching names animate between their positions, sizes, colors, opacity and corner radii. Easing and duration are set per link, and a preview plays in the link popover as you adjust them (#2188).
- Section labels on the canvas. Any frame can be marked as a section, and its name is shown at a fixed size at every zoom level, so you can find your way around a canvas with hundreds of frames while zoomed out (#2193).
- Paste as plain text with Ctrl+Shift+V (Cmd+Shift+V on macOS), which drops fonts, colors and links from the clipboard (#2201).

### Changed

- Export: the default color profile for PNG, JPEG and WebP is now Display P3, so exported images match what wide-gamut displays show on the canvas. sRGB can still be chosen under Export > Advanced (#2210).
- The Tokens panel sorts groups alphabetically by default. The previous manual order can be restored from the panel menu (#2205).

### Deprecated

- Opening format v2 documents (saved by Vellumark 2.x) is deprecated, and support will be removed in 4.4.0. A banner now appears when you open one of these files. Convert your archive with `vmk migrate` before then; the command can process a whole folder at once (#2214).

### Fixed

- Frames with "Clip content" disabled still clipped drop shadows in exported PNG files (#2179).
- Renaming a layer with F2 did not work when the Layers panel was undocked to a second window (#2184).
- Images pasted from a web browser were imported at 72 dpi regardless of their actual resolution, so they appeared too large on the canvas (#2196).
- Searching the Layers panel was case sensitive even with "Match case" turned off (#2199).

### Known issues

- Smart transitions match layers by name only, so two layers with the same name in one frame can animate unpredictably. Give them unique names for now (#2220).
- Section labels are not included in PDF exports (#2223).

### Documentation

- New prototyping guide with examples of smart transitions for menus, cards and tab bars.
- The file format page now includes a table of format versions and the Vellumark releases that read and write each one.

### Internal

- The prototype player was rewritten to share its animation code with the canvas.
- Added performance benchmarks for opening documents with 1,000, 10,000 and 50,000 layers.

### Contributors

Thanks to ana-luz-r, bkovac, dlindqvist, fpaz, hollis-m, irene-zz, jtakeda, lmarchetti, marisol-t, nadia-p, pablo-qh, s-okafor and xavi-ll.

## [4.2.1] - 2026-01-20

### Fixed

- The Plugins panel showed "API 2" for plugins built against API 3, which confused several plugin authors into thinking their update had not been picked up (#2003).
- Plugin hot reload stopped working after the plugin's manifest file was edited, until the app was restarted (#2006).
- Missing translations in the permission prompt for plugins that request network access (#2009).

## [4.2.0] - 2025-12-15

Version 4.2 is mostly about plugins: they load faster, ask for permissions in a clearer way and give better error messages when something goes wrong. There are also a handful of quality-of-life improvements for everyone else, including bulk renaming of layers.

### Added

- Plugin permission prompt. When a plugin asks for network access, clipboard access or file system access, Vellumark shows a single prompt that lists exactly what is requested and why, using the description from the plugin manifest. Choices are remembered per plugin and can be changed later in the Plugins panel (#1971).
- Hot reload for plugin developers. Plugins loaded from a local folder reload automatically when their files change, keeping the plugin panel open and its state where possible (#1975).
- Layers can be renamed in bulk with a pattern. For example, "Card / $n" numbers the selected layers in order, and "$name copy" appends text to the existing names (#1979).

### Changed

- Plugins now load in a separate worker, which keeps the canvas responsive while large plugins start (#1968).
- The plugin error console shows the plugin name, the file and the line number for uncaught exceptions (#1973).
- Plugin API 3: `vellumark.selection.get()` now returns a Promise instead of an array, so plugins must `await` it. The synchronous `vellumark.selection.getSelectionSync()` helper has been removed. Plugins that still call it are disabled on load, with a notice in the Plugins panel (#1984).
- The canvas background color can be set per page instead of per document. Existing documents apply their current color to every page (#1990).

### Fixed

- Plugins that created more than 10,000 layers in one call made the app unresponsive until they finished (#1962).
- Arrow key nudges were applied twice when a plugin panel had focus (#1966).
- The color picker showed hex values in lowercase in some panels and uppercase in others. They are now uppercase everywhere (#1981).
- Plugins that changed text content did not trigger a font load, so the canvas briefly showed a fallback font (#1983).
- Closing the plugin panel while a plugin was still running left a spinner in the toolbar until the app was restarted (#1988).

### Known issues

- Plugins running in the new worker cannot show native file dialogs yet. They can still read and write files they were given permission for (#1995).
- The bulk rename pattern does not support leading zeros for `$n` (#1998).

### Documentation

- The plugin API reference is now generated from the type definitions, so it always matches the current API version.
- New page on plugin permissions, with the exact text users see for each permission.

### Internal

- Plugin type definitions are published as their own package for editor autocompletion.
- The plugin sandbox has its own test suite, run on every pull request.

### Contributors

Thanks to adebayo-o, bkovac, carmen-vd, ehsan-k, gwen-ito, jtakeda, kofi-m, lmarchetti, oskar-w, rhea-n, tomasz-b, uma-rajan and yuki-s.

## [4.1.1] - 2025-10-02

### Fixed

- Out-of-memory crashes on machines with integrated GPUs when working with very large artboards. The maximum artboard size is back to 16,384 px per side until Kiln supports tiled textures. Documents with larger artboards are scaled down on open, with a warning that lists the affected artboards (#1802).
- Design token JSON files exported on Windows used CRLF line endings, which caused noisy diffs in version control (#1806).
- The Tokens panel did not refresh after undoing a token rename (#1809).
- Theme switching in the Tokens panel did not update layers inside collapsed groups until they were expanded (#1812).

## [4.1.0] - 2025-09-09

This release introduces the Tokens panel, the most requested feature on the community forum two years running. It also brings improvements to Flow layout and to the command line tools, which many teams now use in their build pipelines.

### Added

- Tokens panel. Define design tokens for color, spacing, typography, radius and shadow, organize them into groups and themes (for example light and dark), and apply them to layers from the Inspector. A token can point to another token as an alias. Tokens can be imported from and exported to JSON files, so developers can use the same values in code (#1741).
- Flow containers can wrap their children onto multiple rows or columns when they run out of space, with separate gap values for each direction (#1748).
- `vmk export` can export a single page or frame by name with `--page` and `--frame`, instead of the whole document (#1755).

### Changed

- Flow containers default to a gap of 8 px instead of 0 px, which matches what most people set by hand (#1752).
- The Inspector shows the token name next to a value when that value comes from a token, and a small link icon to detach it (#1760).

### Fixed

- Kiln rendered thin strokes (under 0.5 px) as invisible at zoom levels below 50% (#1733).
- Copying a Flow container to another document lost its padding values (#1737).
- The status bar showed the wrong zoom percentage after fitting a selection to the window (#1744).

### Known issues

- Importing token files that use a different nesting style than Vellumark's export can create duplicate groups. Check the import preview before confirming (#1765).
- Tokens cannot be used for gradient stops yet (#1768).

### Documentation

- New Tokens guide with a sample token file for a small design system.
- The Flow layout page now includes wrap examples.

### Internal

- Tokens are stored in a separate section of the document file, so documents without tokens are unchanged.
- Updated the bundled PDF library.

### Contributors

Thanks to ana-luz-r, bkovac, dlindqvist, fpaz, gwen-ito, irene-zz, jtakeda, lmarchetti, marisol-t, pablo-qh, s-okafor and vfontaine.

## [4.0.1] - 2025-07-01

### Fixed

- Kiln failed to start on some older GPUs and left the canvas blank. Vellumark now falls back to the software renderer automatically and shows a notice in the status bar explaining why (#1688).
- Opening a format 4 document created with 3.9 reset the guides on every page (#1691).
- The welcome screen showed the 3.x release notes instead of the 4.0 ones (#1694).
- Flow containers set to "hug contents" grew by one pixel every time the document was reopened, because of a rounding error when reading format 5 files (#1697).
- The CPU fallback renderer drew selection handles at half size on high-density displays (#1699).

## [4.0.0] - 2025-06-10

Vellumark 4.0 is the largest release in the project's history, with more than 900 merged pull requests from 120 contributors. The canvas is drawn by a new GPU renderer, layouts can respond to their content with Flow containers, and the document format has been updated to support both. Documents from 3.x open without changes; once saved in 4.0 they cannot be opened in 3.x, so keep a copy if you share files with people who have not upgraded yet.

### Added

- **Kiln**, a new GPU renderer for the canvas. Kiln uses each platform's native graphics API and keeps panning and zooming smooth in documents with tens of thousands of layers, where the old renderer dropped to a few frames per second. The CPU renderer remains available as a fallback in Preferences > Advanced (#1602).
- Flow containers: frames that arrange their children in a row or column, with padding, gap and alignment, and resize to fit their content. Children can be set to fill the remaining space or keep a fixed size (#1611).
- Document format 5, which stores Flow settings and renderer hints. Format 3 and 4 documents are upgraded when saved (#1618).
- Dark interface theme that follows the operating system setting by default, with a manual override in Preferences > General (#1625).

### Changed

- Maximum artboard size raised from 16,384 px to 32,768 px per side, thanks to Kiln (#1650).
- The Layers panel and the Inspector can be undocked and placed on a second monitor. Their positions are saved per workspace (#1633).

### Removed

- The "Quick Mockup" sidebar, which had been hidden by default since 3.6 (#1644).

### Fixed

- Long layer names were truncated in the middle instead of at the end, which hid the number in names like "Card 12" (#1597).
- Snapping ignored guides that belonged to locked layers (#1605).
- Boolean operations on shapes with more than 2,000 points could take several seconds (#1609).
- The font menu scrolled back to the top every time a font preview finished loading (#1613).
- Exported SVG files used absolute coordinates for every point, which made them roughly twice as large as needed. Relative coordinates are now used where they are shorter (#1621).

### Known issues

- Kiln uses more GPU memory than the old renderer. On machines with less than 2 GB of video memory, very large documents may be slower than in 3.x; switch to the CPU renderer if that happens (#1660).
- Flow containers inside components do not yet support overrides for gap and padding in instances (#1663).

### Documentation

- New "What's new in 4.0" page with short videos of Kiln and Flow containers.
- The file format page explains the move to format 5 and what happens to older documents.

### Internal

- The renderer was rewritten from scratch; the old CPU renderer now lives in its own module and only receives fixes.
- Minimum compiler and toolchain versions were raised for contributors building from source.

### Contributors

Thanks to all 120 contributors to 4.0, and in particular adebayo-o, ana-luz-r, bkovac, carmen-vd, dlindqvist, ehsan-k, fpaz, gwen-ito, hollis-m, irene-zz, jtakeda, kofi-m, lmarchetti, marisol-t, nadia-p, oskar-w, pablo-qh, rhea-n, s-okafor, tomasz-b, uma-rajan, vfontaine and wren-c, who reviewed most of the renderer work.
