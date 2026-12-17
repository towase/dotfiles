# promptpick: pick a stocked prompt under ~/.agents/prompts via fzf and copy it to the clipboard.
# Copies the "## プロンプト" section without its wrapping code fence.
# Falls back to the whole body after the frontmatter when the heading is missing.
# Requires: fzf, pbcopy
promptpick() {
  if ! command -v fzf >/dev/null || ! command -v pbcopy >/dev/null; then
    print -u2 "promptpick: requires fzf and pbcopy in PATH"
    return 1
  fi

  local dir="$HOME/.agents/prompts"
  local -a files
  files=("$dir"/*.md(N))
  if (( ${#files} == 0 )); then
    print -u2 "promptpick: no prompts in ${dir}. Add dot_agents/prompts/<slug>.md to the dotfiles repo and run chezmoi apply"
    return 1
  fi

  local file title list=""
  for file in $files; do
    title=$(awk '
      NR > 1 && $0 == "---" { exit }
      /^title:[ \t]*/ { sub(/^title:[ \t]*/, ""); print; exit }
    ' "$file")
    list+="${title:-${file:t:r}}"$'\t'"${file}"$'\n'
  done

  local picked
  picked=$(print -rn -- "$list" \
    | fzf --delimiter=$'\t' --with-nth=1 \
          --prompt='prompt> ' \
          --preview 'command cat {2}' \
          --preview-window=right:60%:wrap) || return 130
  [[ -z "$picked" ]] && return 130
  file="${picked##*$'\t'}"

  # Headings and fences are tracked together because a prompt may contain
  # "## " lines or nested fences inside its own code block.
  local text
  text=$(awk '
    NR == 1 && $0 == "---" { fm = 1; next }
    fm { if ($0 == "---") fm = 0; next }
    { line[++n] = $0 }
    END {
      first = 1; last = n; mark = ""
      for (i = 1; i <= n; i++) {
        if (mark == "") {
          if (match(line[i], /^```+/)) { mark = substr(line[i], 1, RLENGTH); continue }
          if (found && line[i] ~ /^##? /) { last = i - 1; break }
          if (!found && line[i] == "## プロンプト") { found = 1; first = i + 1 }
        } else if (line[i] == mark) {
          mark = ""
        }
      }
      while (first <= last && line[first] ~ /^[ \t]*$/) first++
      while (last >= first && line[last] ~ /^[ \t]*$/) last--
      if (first < last && match(line[first], /^```+/)) {
        mark = substr(line[first], 1, RLENGTH)
        for (i = first + 1; i <= last; i++) if (line[i] == mark) break
        if (i == last) { first++; last-- }
      }
      for (i = first; i <= last; i++) print line[i]
    }
  ' "$file")
  if [[ -z "$text" ]]; then
    print -u2 "promptpick: ${file} has no prompt text. Write it under a \"## プロンプト\" heading"
    return 1
  fi

  print -rn -- "$text" | pbcopy
  print -r -- "» copied ${file:t} to the clipboard"
}
