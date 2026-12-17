brew "aqua"
brew "mise"
brew "zsh-completions"

# exception: aqua non-supported or macOS integration dependency
brew "ffmpeg"
# exception: aqua non-supported or macOS integration dependency
brew "imagemagick"
# exception: aqua non-supported or macOS integration dependency
brew "exiftool"
# exception: aqua non-supported or macOS integration dependency
brew "hstr"
# exception: aqua package not found for GNU tree
brew "tree"
# exception: aqua package not found for ni
brew "ni"
# exception: aqua non-supported; PostgreSQL client only (psql/pg_dump). keg-only, so force-link
brew "libpq", link: true
# exception: aqua non-supported
tap "k1LoW/tap"
brew "k1LoW/tap/mo"
# exception: aqua-distributed binary blocked by macOS Gatekeeper (revoked OpenAI signing cert)
cask "codex"
# exception: user-requested Homebrew Cask installation for Devin CLI
cask "devin-cli"
# exception: GUI app — drawio skill の PNG/SVG/PDF エクスポートに使う draw.io Desktop CLI バックエンド
cask "drawio"
# exception: aqua package not found for aria2; xcodes が .xip の分割・再開ダウンロードに使う
brew "aria2"
# exception: font — aqua はフォントを扱わない。brew 所有者のホームではなく全ユーザー共通の /Library/Fonts に入れる。Rex のターミナルフォント（JetBrains Mono + BIZ UDゴシック、Nerd Font アイコン入り）
cask "font-udev-gothic-nf", args: { fontdir: "/Library/Fonts" }
# exception: font — aqua はフォントを扱わない。brew 所有者のホームではなく全ユーザー共通の /Library/Fonts に入れる
cask "font-hack-nerd-font", args: { fontdir: "/Library/Fonts" }
