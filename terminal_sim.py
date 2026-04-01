from copy import deepcopy
import fnmatch
import ntpath
import re


MAX_TERMINAL_REGEX_PATTERN_LENGTH = 240
MAX_TERMINAL_REGEX_COMMAND_LENGTH = 240
MAX_TERMINAL_STATE_PATH_DEPTH = 8


class TerminalSimEngine:
    def terminal_has_final_choice(self, question):
        return bool(question.get("options")) and question.get("answer") is not None

    def normalize_terminal_command(self, command):
        normalized = " ".join(command.strip().lower().split())
        normalized = normalized.replace("%systemroot%", "c:\\windows")
        normalized = normalized.replace("%windir%", "c:\\windows")
        return normalized

    def build_terminal_initial_state(self, question):
        state = deepcopy(question.get("terminal_initial_state", {}))
        terminal_state = state.setdefault("terminal", {})
        terminal_state["cwd"] = self.canonicalize_terminal_path(
            terminal_state.get("cwd") or question.get("terminal_working_directory") or self.prompt_directory(question)
        )
        terminal_state.setdefault("filesystem_enabled", "filesystem" in state)
        if "filesystem" in state:
            state["filesystem"] = self.prepare_terminal_filesystem(state["filesystem"])
        return state

    def prompt_directory(self, question):
        prompt = question.get("terminal_prompt", "C:\\>")
        return prompt[:-1] if prompt.endswith(">") else prompt

    def canonicalize_terminal_path(self, raw_path):
        cleaned = (raw_path or "C:\\").strip().strip('"').replace("/", "\\")
        if not cleaned:
            cleaned = "C:\\"
        if re.fullmatch(r"[a-z]:", cleaned):
            cleaned = f"{cleaned}\\"
        if cleaned.startswith("\\") and not re.match(r"[a-z]:\\", cleaned, re.IGNORECASE):
            cleaned = f"C:{cleaned}"
        if not re.match(r"[a-z]:\\", cleaned, re.IGNORECASE):
            cleaned = ntpath.join("C:\\", cleaned.lstrip("\\"))
        normalized = ntpath.normpath(cleaned)
        if re.fullmatch(r"[a-z]:", normalized):
            normalized = f"{normalized}\\"
        return normalized

    def display_terminal_path(self, path):
        if re.match(r"^[a-z]:", path, re.IGNORECASE):
            return f"{path[0].upper()}{path[1:]}"
        return path

    def get_terminal_cwd(self, state, question):
        terminal_state = state.setdefault("terminal", {})
        if not terminal_state.get("cwd"):
            terminal_state["cwd"] = self.canonicalize_terminal_path(
                question.get("terminal_working_directory") or self.prompt_directory(question)
            )
        return terminal_state["cwd"]

    def terminal_prompt_for_state(self, question, state):
        editor = state.setdefault("terminal", {}).get("editor")
        if editor is not None:
            return f"EDIT {ntpath.basename(editor['path'])}>"
        return f"{self.display_terminal_path(self.get_terminal_cwd(state, question))}>"

    def expand_terminal_variables(self, text, state, question):
        replacements = {
            "%systemroot%": "C:\\Windows",
            "%windir%": "C:\\Windows",
            "%cd%": self.get_terminal_cwd(state, question),
        }
        for key, value in question.get("terminal_environment", {}).items():
            replacements[f"%{key.lower()}%"] = value
        expanded = text
        for key, value in replacements.items():
            expanded = re.sub(re.escape(key), lambda _match, replacement=value: replacement, expanded, flags=re.IGNORECASE)
        return expanded

    def split_terminal_arguments(self, command):
        return [
            token[1:-1] if len(token) >= 2 and token[0] == token[-1] == '"' else token
            for token in re.findall(r'"[^"]*"|\S+', command)
        ]

    def split_terminal_unquoted(self, command, delimiter):
        parts = []
        current = []
        in_quotes = False
        index = 0
        while index < len(command):
            character = command[index]
            if character == '"':
                in_quotes = not in_quotes
                current.append(character)
                index += 1
                continue
            if not in_quotes and command.startswith(delimiter, index):
                parts.append("".join(current).strip())
                current = []
                index += len(delimiter)
                continue
            current.append(character)
            index += 1
        parts.append("".join(current).strip())
        return [part for part in parts if part]

    def parse_terminal_output_redirection(self, command):
        in_quotes = False
        for index, character in enumerate(command):
            if character == '"':
                in_quotes = not in_quotes
                continue
            if not in_quotes and character == ">":
                append = index + 1 < len(command) and command[index + 1] == ">"
                split_index = index + 2 if append else index + 1
                return command[:index].strip(), command[split_index:].strip(), append
        return command.strip(), None, False

    def parse_terminal_input_redirection(self, command):
        in_quotes = False
        for index, character in enumerate(command):
            if character == '"':
                in_quotes = not in_quotes
                continue
            if not in_quotes and character == "<":
                return command[:index].strip(), command[index + 1 :].strip()
        return command.strip(), None

    def normalize_terminal_path(self, raw_path, state, question):
        expanded = self.expand_terminal_variables(raw_path or "", state, question).strip()
        expanded = expanded.strip('"').replace("/", "\\")
        cwd = self.get_terminal_cwd(state, question)
        if not expanded or expanded == ".":
            return cwd
        if expanded.startswith("\\") and not re.match(r"[a-z]:\\", expanded, re.IGNORECASE):
            expanded = f"{cwd[:2]}{expanded}"
        elif not re.match(r"[a-z]:\\", expanded, re.IGNORECASE) and not re.fullmatch(r"[a-z]:", expanded):
            expanded = ntpath.join(cwd, expanded)
        normalized = ntpath.normpath(expanded)
        if re.fullmatch(r"[a-z]:", normalized):
            normalized = f"{normalized}\\"
        return self.canonicalize_terminal_path(normalized)

    def filesystem_key(self, path):
        return self.canonicalize_terminal_path(path).lower()

    def terminal_has_wildcards(self, path):
        return "*" in path or "?" in path

    def parent_terminal_path(self, path):
        normalized = self.canonicalize_terminal_path(path)
        trimmed = normalized.rstrip("\\")
        if re.fullmatch(r"[a-z]:", trimmed):
            return f"{trimmed}\\"
        parent = ntpath.dirname(trimmed)
        if re.fullmatch(r"[a-z]:", parent):
            parent = f"{parent}\\"
        return parent or normalized

    def prepare_terminal_filesystem(self, filesystem):
        entries = {}
        raw_entries = filesystem.get("entries", [])
        if isinstance(raw_entries, dict):
            raw_entries = [{"path": path, **data} for path, data in raw_entries.items()]
        for raw_entry in raw_entries:
            entry = deepcopy(raw_entry)
            path = self.canonicalize_terminal_path(entry["path"])
            entry["path"] = path
            entry.setdefault("type", "file" if "content" in entry else "dir")
            entry.setdefault("name", ntpath.basename(path.rstrip("\\")) or self.display_terminal_path(path))
            if entry["type"] == "file":
                entry.setdefault("content", "")
            entries[self.filesystem_key(path)] = entry
            self.ensure_terminal_directory(entries, self.parent_terminal_path(path))
        return {"entries": entries}

    def ensure_terminal_directory(self, entries, path):
        current = self.canonicalize_terminal_path(path)
        while True:
            key = self.filesystem_key(current)
            if key not in entries:
                entries[key] = {
                    "path": current,
                    "type": "dir",
                    "name": ntpath.basename(current.rstrip("\\")) or self.display_terminal_path(current),
                }
            parent = self.parent_terminal_path(current)
            if parent == current:
                break
            current = parent

    def filesystem_enabled(self, state):
        return bool(state.get("filesystem", {}).get("entries"))

    def get_terminal_filesystem_entry(self, state, path):
        return state.get("filesystem", {}).get("entries", {}).get(self.filesystem_key(path))

    def set_terminal_filesystem_entry(self, state, entry):
        filesystem = state.setdefault("filesystem", {"entries": {}})
        filesystem.setdefault("entries", {})
        path = self.canonicalize_terminal_path(entry["path"])
        entry = deepcopy(entry)
        entry["path"] = path
        entry.setdefault("name", ntpath.basename(path.rstrip("\\")) or self.display_terminal_path(path))
        if entry.get("type") == "file":
            entry.setdefault("content", "")
        filesystem["entries"][self.filesystem_key(path)] = entry
        self.ensure_terminal_directory(filesystem["entries"], self.parent_terminal_path(path))

    def remove_terminal_filesystem_entry(self, state, path):
        filesystem = state.get("filesystem", {}).get("entries", {})
        normalized = self.canonicalize_terminal_path(path)
        prefix = self.filesystem_key(normalized)
        for key in list(filesystem):
            if key == prefix or key.startswith(f"{prefix}\\"):
                filesystem.pop(key)

    def rename_terminal_filesystem_entry(self, state, source_path, destination_path):
        filesystem = state.get("filesystem", {}).get("entries", {})
        source = self.canonicalize_terminal_path(source_path)
        destination = self.canonicalize_terminal_path(destination_path)
        source_key = self.filesystem_key(source)
        source_entry = filesystem.get(source_key)
        if source_entry is None:
            return False
        descendants = [
            (key, value)
            for key, value in filesystem.items()
            if key == source_key or key.startswith(f"{source_key}\\")
        ]
        for key, _value in descendants:
            filesystem.pop(key, None)
        for _key, value in descendants:
            suffix = value["path"][len(source):]
            new_path = self.canonicalize_terminal_path(f"{destination}{suffix}")
            updated = deepcopy(value)
            updated["path"] = new_path
            updated["name"] = ntpath.basename(new_path.rstrip("\\")) or self.display_terminal_path(new_path)
            filesystem[self.filesystem_key(new_path)] = updated
        self.ensure_terminal_directory(filesystem, self.parent_terminal_path(destination))
        return True

    def list_terminal_directory_entries(self, state, directory_path):
        normalized = self.canonicalize_terminal_path(directory_path)
        filesystem = state.get("filesystem", {}).get("entries", {})
        children = []
        for entry in filesystem.values():
            if entry["path"] == normalized:
                continue
            if self.parent_terminal_path(entry["path"]) == normalized:
                children.append(entry)
        return sorted(children, key=lambda item: (item.get("type") != "dir", item["name"].lower()))

    def expand_terminal_glob(self, state, path_pattern, question, expected_type=None):
        if not self.filesystem_enabled(state):
            return []
        normalized_pattern = self.normalize_terminal_path(path_pattern, state, question)
        if not self.terminal_has_wildcards(normalized_pattern):
            entry = self.get_terminal_filesystem_entry(state, normalized_pattern)
            if entry is None:
                return []
            if expected_type is not None and entry.get("type") != expected_type:
                return []
            return [entry]

        directory = self.parent_terminal_path(normalized_pattern)
        filename_pattern = ntpath.basename(normalized_pattern)
        matches = []
        for entry in self.list_terminal_directory_entries(state, directory):
            if expected_type is not None and entry.get("type") != expected_type:
                continue
            if fnmatch.fnmatch(entry["name"].lower(), filename_pattern.lower()):
                matches.append(entry)
        return matches

    def format_terminal_dir_output(self, state, directory_path, entries=None):
        directory = self.canonicalize_terminal_path(directory_path)
        entry = self.get_terminal_filesystem_entry(state, directory)
        if entry is None or entry.get("type") != "dir":
            return "File Not Found"
        lines = [f" Directory of {self.display_terminal_path(directory)}", ""]
        for child in entries if entries is not None else self.list_terminal_directory_entries(state, directory):
            if child.get("type") == "dir":
                lines.append(f"    <DIR>          {child['name']}")
            else:
                lines.append(f"{len(child.get('content', '')):>15} {child['name']}")
        return "\n".join(lines)

    def write_terminal_file(self, state, path, content, append=False):
        target = self.canonicalize_terminal_path(path)
        parent = self.parent_terminal_path(target)
        parent_entry = self.get_terminal_filesystem_entry(state, parent)
        if parent_entry is None or parent_entry.get("type") != "dir":
            return False
        existing = self.get_terminal_filesystem_entry(state, target)
        if existing is not None and existing.get("type") == "dir":
            return False
        new_content = content
        if append and existing is not None:
            existing_content = existing.get("content", "")
            if existing_content and content:
                new_content = f"{existing_content}\n{content}"
            elif existing_content:
                new_content = existing_content
        self.set_terminal_filesystem_entry(
            state,
            {
                "path": target,
                "type": "file",
                "content": new_content,
            },
        )
        return True

    def decode_terminal_text_argument(self, value):
        return value.replace("\\n", "\n")

    def format_terminal_editor_view(self, entry):
        lines = entry.get("content", "").splitlines()
        if not lines:
            return "1: "
        return "\n".join(f"{index + 1}: {line}" for index, line in enumerate(lines))

    def open_terminal_editor(self, state, path, content):
        lines = content.splitlines() if content else []
        state.setdefault("terminal", {})["editor"] = {
            "path": self.canonicalize_terminal_path(path),
            "buffer": lines,
            "saved_content": content,
            "dirty": False,
        }

    def get_terminal_editor(self, state):
        return state.setdefault("terminal", {}).get("editor")

    def close_terminal_editor(self, state):
        state.setdefault("terminal", {}).pop("editor", None)

    def terminal_editor_content(self, editor):
        return "\n".join(editor.get("buffer", []))

    def write_terminal_editor_buffer(self, state, editor):
        content = self.terminal_editor_content(editor)
        if not self.write_terminal_file(state, editor["path"], content, append=False):
            return False
        editor["saved_content"] = content
        editor["dirty"] = False
        return True

    def terminal_editor_help_text(self):
        return (
            "Editor commands: .view, .set <line> <text>, .insert <line> <text>, .del <line>, "
            ".append <text>, .write, .wq, .quit, .discard"
        )

    def terminal_editor_intro_text(self, state):
        editor = self.get_terminal_editor(state)
        if editor is None:
            return ""
        entry = {"content": self.terminal_editor_content(editor)}
        return (
            f"Editing {self.display_terminal_path(editor['path'])}\n"
            f"{self.terminal_editor_help_text()}\n\n"
            f"{self.format_terminal_editor_view(entry)}"
        )

    def handle_terminal_editor_input(self, state, raw_command):
        editor = self.get_terminal_editor(state)
        if editor is None:
            return None

        command = raw_command.strip()
        if not command:
            return "", True, False

        if not command.startswith("."):
            editor.setdefault("buffer", []).append(self.decode_terminal_text_argument(command))
            editor["dirty"] = True
            return "1 line appended to buffer.", True, False

        tokens = self.split_terminal_arguments(command)
        editor_command = tokens[0].lower()

        if editor_command in (".help", ".?"):
            return self.terminal_editor_help_text(), True, False

        if editor_command in (".view", ".print"):
            return self.format_terminal_editor_view({"content": self.terminal_editor_content(editor)}), True, False

        if editor_command == ".append":
            if len(tokens) < 2:
                return "The syntax of the command is incorrect.", False, False
            editor.setdefault("buffer", []).append(self.decode_terminal_text_argument(" ".join(tokens[1:])))
            editor["dirty"] = True
            return "1 line appended to buffer.", True, False

        if editor_command == ".insert":
            if len(tokens) < 3 or not tokens[1].isdigit():
                return "The syntax of the command is incorrect.", False, False
            line_number = int(tokens[1])
            buffer = editor.setdefault("buffer", [])
            if line_number < 1 or line_number > len(buffer) + 1:
                return "The system cannot find the line specified.", False, False
            buffer.insert(line_number - 1, self.decode_terminal_text_argument(" ".join(tokens[2:])))
            editor["dirty"] = True
            return "1 line inserted.", True, False

        if editor_command in (".set", ".replace"):
            if len(tokens) < 3 or not tokens[1].isdigit():
                return "The syntax of the command is incorrect.", False, False
            line_number = int(tokens[1])
            buffer = editor.setdefault("buffer", [])
            if line_number < 1 or line_number > len(buffer):
                return "The system cannot find the line specified.", False, False
            buffer[line_number - 1] = self.decode_terminal_text_argument(" ".join(tokens[2:]))
            editor["dirty"] = True
            return "1 line updated.", True, False

        if editor_command in (".del", ".delete"):
            if len(tokens) != 2 or not tokens[1].isdigit():
                return "The syntax of the command is incorrect.", False, False
            line_number = int(tokens[1])
            buffer = editor.setdefault("buffer", [])
            if line_number < 1 or line_number > len(buffer):
                return "The system cannot find the line specified.", False, False
            buffer.pop(line_number - 1)
            editor["dirty"] = True
            return "1 line removed.", True, False

        if editor_command == ".write":
            if not self.write_terminal_editor_buffer(state, editor):
                return "The system cannot find the path specified.", False, False
            return "1 file written.", True, False

        if editor_command in (".wq", ".save"):
            if not self.write_terminal_editor_buffer(state, editor):
                return "The system cannot find the path specified.", False, False
            self.close_terminal_editor(state)
            return "1 file written.\nEditor closed.", True, False

        if editor_command in (".quit", ".exit"):
            if editor.get("dirty"):
                return "Unsaved changes remain. Use .write, .wq, or .discard.", False, False
            self.close_terminal_editor(state)
            return "Editor closed.", True, False

        if editor_command in (".discard", ".cancel"):
            self.close_terminal_editor(state)
            return "Changes discarded. Editor closed.", True, False

        return "The syntax of the command is incorrect.", False, False

    def terminal_condition_matches(self, question, state, path, expected):
        if path.startswith("fs.exists:"):
            target = self.normalize_terminal_path(path.split(":", 1)[1], state, question)
            return (self.get_terminal_filesystem_entry(state, target) is not None) == bool(expected)
        if path.startswith("fs.type:"):
            target = self.normalize_terminal_path(path.split(":", 1)[1], state, question)
            entry = self.get_terminal_filesystem_entry(state, target)
            return entry is not None and entry.get("type") == expected
        if path.startswith("fs.content:"):
            target = self.normalize_terminal_path(path.split(":", 1)[1], state, question)
            entry = self.get_terminal_filesystem_entry(state, target)
            return entry is not None and entry.get("content", "") == expected
        if path.startswith("fs.contains:"):
            target = self.normalize_terminal_path(path.split(":", 1)[1], state, question)
            entry = self.get_terminal_filesystem_entry(state, target)
            return entry is not None and expected in entry.get("content", "")
        return self.get_terminal_state_value(state, path) == expected

    def get_terminal_state_value(self, state, path):
        current = state
        for part in path.split("."):
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        return current

    def terminal_state_path_parts(self, path):
        if not isinstance(path, str):
            return None
        parts = [part.strip() for part in path.split(".")]
        if not parts or any(not part for part in parts):
            return None
        if len(parts) > MAX_TERMINAL_STATE_PATH_DEPTH:
            return None
        if any(not re.fullmatch(r"[A-Za-z0-9_-]+", part) for part in parts):
            return None
        return parts

    def set_terminal_state_value(self, state, path, value):
        parts = self.terminal_state_path_parts(path)
        if parts is None:
            return False
        current = state
        for part in parts[:-1]:
            next_value = current.get(part)
            if next_value is None:
                next_value = {}
                current[part] = next_value
            elif not isinstance(next_value, dict):
                return False
            current = next_value
        current[parts[-1]] = deepcopy(value)
        return True

    def terminal_regex_body_has_quantifier(self, pattern_body):
        escaped = False
        in_character_class = False
        for character in pattern_body:
            if escaped:
                escaped = False
                continue
            if character == "\\":
                escaped = True
                continue
            if in_character_class:
                if character == "]":
                    in_character_class = False
                continue
            if character == "[":
                in_character_class = True
                continue
            if character in {"*", "+", "?", "{"}:
                return True
        return False

    def terminal_regex_has_nested_quantifiers(self, pattern):
        stack = []
        escaped = False
        in_character_class = False
        for index, character in enumerate(pattern):
            if escaped:
                escaped = False
                continue
            if character == "\\":
                escaped = True
                continue
            if in_character_class:
                if character == "]":
                    in_character_class = False
                continue
            if character == "[":
                in_character_class = True
                continue
            if character == "(":
                stack.append(index)
                continue
            if character != ")" or not stack:
                continue
            group_start = stack.pop()
            next_index = index + 1
            if next_index >= len(pattern):
                continue
            next_character = pattern[next_index]
            has_outer_quantifier = next_character in {"*", "+", "?"}
            if not has_outer_quantifier and next_character == "{":
                quantifier_end = pattern.find("}", next_index + 1)
                has_outer_quantifier = quantifier_end != -1
            if not has_outer_quantifier:
                continue
            if self.terminal_regex_body_has_quantifier(pattern[group_start + 1 : index]):
                return True
        return False

    def terminal_regex_is_safe(self, pattern, normalized_command):
        if not isinstance(pattern, str) or not pattern.strip():
            return False
        if len(pattern) > MAX_TERMINAL_REGEX_PATTERN_LENGTH:
            return False
        if len(normalized_command) > MAX_TERMINAL_REGEX_COMMAND_LENGTH:
            return False
        if self.terminal_regex_has_nested_quantifiers(pattern):
            return False
        try:
            re.compile(pattern)
        except re.error:
            return False
        return True

    def terminal_rule_matches(self, rule, normalized_command):
        exact_matches = []
        if "match" in rule:
            exact_matches.append(rule["match"])
        exact_matches.extend(rule.get("matches", []))
        if any(self.normalize_terminal_command(candidate) == normalized_command for candidate in exact_matches):
            return True

        prefix_matches = []
        if "prefix" in rule:
            prefix_matches.append(rule["prefix"])
        prefix_matches.extend(rule.get("prefixes", []))
        for prefix in prefix_matches:
            normalized_prefix = self.normalize_terminal_command(prefix)
            if normalized_command == normalized_prefix or normalized_command.startswith(f"{normalized_prefix} "):
                return True

        contains_matches = []
        if "contains" in rule:
            contains_matches.append(rule["contains"])
        contains_matches.extend(rule.get("contains_any", []))
        if any(self.normalize_terminal_command(candidate) in normalized_command for candidate in contains_matches):
            return True

        regex_matches = []
        if "regex" in rule:
            regex_matches.append(rule["regex"])
        regex_matches.extend(rule.get("regexes", []))
        for pattern in regex_matches:
            if not self.terminal_regex_is_safe(pattern, normalized_command):
                continue
            if re.fullmatch(pattern, normalized_command):
                return True

        return False

    def terminal_conditions_met(self, question, state, conditions):
        return all(
            self.terminal_condition_matches(question, state, path, expected)
            for path, expected in conditions.items()
        )

    def apply_terminal_effects(self, state, effects):
        for path, value in effects.get("set", {}).items():
            self.set_terminal_state_value(state, path, value)

    def terminal_builtin_response(self, question, state, raw_command, input_data=None):
        editor_response = self.handle_terminal_editor_input(state, raw_command)
        if editor_response is not None:
            output, succeeded, stop_chain = editor_response
            return {"output": output, "succeeded": succeeded, "stop_chain": stop_chain}

        expanded_command = self.expand_terminal_variables(raw_command, state, question)
        tokens = self.split_terminal_arguments(expanded_command)
        if not tokens:
            return {"output": input_data if input_data is not None else "", "succeeded": True, "stop_chain": False}

        command = tokens[0].lower()
        if command in ("cls", "clear"):
            return {
                "output": "Simulation note: screen clearing is not modeled, so prior command history remains visible.",
                "succeeded": True,
                "stop_chain": False,
            }
        if command in ("help", "?"):
            return {
                "output": question.get(
                    "terminal_help",
                    "Supported commands are scenario-specific. Try common Windows diagnostic commands relevant to the issue.",
                ),
                "succeeded": True,
                "stop_chain": False,
            }
        if command == "echo":
            if len(tokens) == 1:
                return {"output": "ECHO is on.", "succeeded": True, "stop_chain": False}
            return {
                "output": self.decode_terminal_text_argument(" ".join(tokens[1:])),
                "succeeded": True,
                "stop_chain": False,
            }
        if command in ("find", "findstr"):
            ignore_case = any(token.lower() == "/i" for token in tokens[1:])
            arguments = [token for token in tokens[1:] if not token.startswith("/")]
            search_input = input_data
            if search_input is None and len(arguments) >= 2 and self.filesystem_enabled(state):
                matches = self.expand_terminal_glob(state, arguments[-1], question, expected_type="file")
                if matches:
                    search_input = "\n".join(match.get("content", "") for match in matches)
                    arguments = arguments[:-1]
                else:
                    return {
                        "output": "The system cannot find the file specified.",
                        "succeeded": False,
                        "stop_chain": False,
                    }
            if not arguments or search_input is None:
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            pattern = self.decode_terminal_text_argument(" ".join(arguments))
            if ignore_case:
                lines = [line for line in search_input.splitlines() if pattern.lower() in line.lower()]
            else:
                lines = [line for line in search_input.splitlines() if pattern in line]
            return {"output": "\n".join(lines), "succeeded": bool(lines), "stop_chain": False}
        if command == "more":
            page_input = input_data
            if page_input is None and len(tokens) >= 2 and self.filesystem_enabled(state):
                matches = self.expand_terminal_glob(state, " ".join(tokens[1:]), question, expected_type="file")
                if not matches:
                    return {
                        "output": "The system cannot find the file specified.",
                        "succeeded": False,
                        "stop_chain": False,
                    }
                page_input = "\n".join(match.get("content", "") for match in matches)
            if page_input is None:
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            return {"output": page_input, "succeeded": True, "stop_chain": False}
        if command == "sort":
            sort_input = input_data
            if sort_input is None and len(tokens) >= 2 and self.filesystem_enabled(state):
                matches = self.expand_terminal_glob(state, " ".join(tokens[1:]), question, expected_type="file")
                if not matches:
                    return {
                        "output": "The system cannot find the file specified.",
                        "succeeded": False,
                        "stop_chain": False,
                    }
                sort_input = "\n".join(match.get("content", "") for match in matches)
            if sort_input is None:
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            return {
                "output": "\n".join(sorted(sort_input.splitlines(), key=str.lower)),
                "succeeded": True,
                "stop_chain": False,
            }
        if command in ("cd", "chdir"):
            if len(tokens) == 1:
                return {
                    "output": self.display_terminal_path(self.get_terminal_cwd(state, question)),
                    "succeeded": True,
                    "stop_chain": False,
                }
            arguments = tokens[1:]
            if arguments and arguments[0].lower() == "/d":
                arguments = arguments[1:]
            target = " ".join(arguments) if arguments else ""
            new_path = self.normalize_terminal_path(target, state, question)
            entry = self.get_terminal_filesystem_entry(state, new_path)
            if self.filesystem_enabled(state) and (entry is None or entry.get("type") != "dir"):
                return {"output": "The system cannot find the path specified.", "succeeded": False, "stop_chain": False}
            state.setdefault("terminal", {})["cwd"] = new_path
            return {"output": "", "succeeded": True, "stop_chain": False}

        if command == "dir":
            if not self.filesystem_enabled(state):
                return None
            target = " ".join(tokens[1:]) if len(tokens) > 1 else self.get_terminal_cwd(state, question)
            target_path = self.normalize_terminal_path(target, state, question)
            if self.terminal_has_wildcards(target_path):
                directory = self.parent_terminal_path(target_path)
                matches = self.expand_terminal_glob(state, target, question)
                if not matches:
                    return {"output": "File Not Found", "succeeded": False, "stop_chain": False}
                return {
                    "output": self.format_terminal_dir_output(state, directory, entries=matches),
                    "succeeded": True,
                    "stop_chain": False,
                }
            entry = self.get_terminal_filesystem_entry(state, target_path)
            if entry is None or entry.get("type") != "dir":
                return {"output": "File Not Found", "succeeded": False, "stop_chain": False}
            return {
                "output": self.format_terminal_dir_output(state, target_path),
                "succeeded": True,
                "stop_chain": False,
            }

        if command == "type":
            if not self.filesystem_enabled(state):
                return None
            if len(tokens) < 2:
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            matches = self.expand_terminal_glob(state, " ".join(tokens[1:]), question, expected_type="file")
            if not matches:
                return {
                    "output": "The system cannot find the file specified.",
                    "succeeded": False,
                    "stop_chain": False,
                }
            if len(matches) == 1:
                return {"output": matches[0].get("content", ""), "succeeded": True, "stop_chain": False}
            return {
                "output": "\n".join(match.get("content", "") for match in matches),
                "succeeded": True,
                "stop_chain": False,
            }

        if command in ("ren", "rename"):
            if not self.filesystem_enabled(state):
                return None
            if len(tokens) < 3:
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            source_path = self.normalize_terminal_path(tokens[1], state, question)
            if "\\" in tokens[2] or ":" in tokens[2]:
                destination_path = self.normalize_terminal_path(tokens[2], state, question)
            else:
                destination_path = self.canonicalize_terminal_path(
                    ntpath.join(self.parent_terminal_path(source_path), tokens[2])
                )
            if not self.rename_terminal_filesystem_entry(state, source_path, destination_path):
                return {
                    "output": "The system cannot find the file specified.",
                    "succeeded": False,
                    "stop_chain": False,
                }
            return {"output": "", "succeeded": True, "stop_chain": False}

        if command == "copy":
            if not self.filesystem_enabled(state):
                return None
            if len(tokens) < 3:
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            source_matches = self.expand_terminal_glob(state, tokens[1], question, expected_type="file")
            if not source_matches:
                return {
                    "output": "The system cannot find the file specified.",
                    "succeeded": False,
                    "stop_chain": False,
                }
            destination_path = self.normalize_terminal_path(tokens[2], state, question)
            destination_entry = self.get_terminal_filesystem_entry(state, destination_path)
            if len(source_matches) > 1 and (destination_entry is None or destination_entry.get("type") != "dir"):
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            copy_count = 0
            for source_entry in source_matches:
                final_destination = destination_path
                if destination_entry is not None and destination_entry.get("type") == "dir":
                    final_destination = self.canonicalize_terminal_path(
                        ntpath.join(destination_path, ntpath.basename(source_entry["path"]))
                    )
                copied = deepcopy(source_entry)
                copied["path"] = final_destination
                copied["name"] = ntpath.basename(final_destination)
                self.set_terminal_filesystem_entry(state, copied)
                copy_count += 1
            return {"output": f"{copy_count:>9} file(s) copied.", "succeeded": True, "stop_chain": False}

        if command in ("del", "erase"):
            if not self.filesystem_enabled(state):
                return None
            if len(tokens) < 2:
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            matches = self.expand_terminal_glob(state, " ".join(tokens[1:]), question, expected_type="file")
            if not matches:
                target_path = self.normalize_terminal_path(" ".join(tokens[1:]), state, question)
                return {
                    "output": "Could Not Find " + self.display_terminal_path(target_path),
                    "succeeded": False,
                    "stop_chain": False,
                }
            for entry in matches:
                self.remove_terminal_filesystem_entry(state, entry["path"])
            return {"output": "", "succeeded": True, "stop_chain": False}

        if command in ("edit", "notepad"):
            if not self.filesystem_enabled(state):
                return None
            if len(tokens) < 2:
                return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}
            target_path = self.normalize_terminal_path(tokens[1], state, question)
            entry = self.get_terminal_filesystem_entry(state, target_path)
            parent_entry = self.get_terminal_filesystem_entry(state, self.parent_terminal_path(target_path))
            if entry is None:
                if parent_entry is None or parent_entry.get("type") != "dir":
                    return {
                        "output": "The system cannot find the file specified.",
                        "succeeded": False,
                        "stop_chain": False,
                    }
                entry_content = ""
            elif entry.get("type") != "file":
                return {"output": "The system cannot find the file specified.", "succeeded": False, "stop_chain": False}
            else:
                entry_content = entry.get("content", "")
            if len(tokens) == 2:
                self.open_terminal_editor(state, target_path, entry_content)
                return {"output": self.terminal_editor_intro_text(state), "succeeded": True, "stop_chain": True}
            subcommand = tokens[2].lower()
            if entry is None:
                return {"output": "The system cannot find the file specified.", "succeeded": False, "stop_chain": False}
            if subcommand == "/replace" and len(tokens) >= 5:
                old_value = self.decode_terminal_text_argument(tokens[3])
                new_value = self.decode_terminal_text_argument(" ".join(tokens[4:]))
                count = entry.get("content", "").count(old_value)
                entry["content"] = entry.get("content", "").replace(old_value, new_value)
                self.set_terminal_filesystem_entry(state, entry)
                return {
                    "output": f"{count} replacement(s) made.",
                    "succeeded": count > 0,
                    "stop_chain": False,
                }
            if subcommand == "/delete" and len(tokens) >= 4:
                pattern = self.decode_terminal_text_argument(" ".join(tokens[3:]))
                lines = [line for line in entry.get("content", "").splitlines() if pattern not in line]
                deleted = len(entry.get("content", "").splitlines()) - len(lines)
                entry["content"] = "\n".join(lines)
                self.set_terminal_filesystem_entry(state, entry)
                return {"output": f"{deleted} line(s) removed.", "succeeded": deleted > 0, "stop_chain": False}
            if subcommand == "/append" and len(tokens) >= 4:
                appended = self.decode_terminal_text_argument(" ".join(tokens[3:]))
                current = entry.get("content", "")
                entry["content"] = f"{current}\n{appended}" if current else appended
                self.set_terminal_filesystem_entry(state, entry)
                return {"output": "1 line appended.", "succeeded": True, "stop_chain": False}
            if subcommand == "/set" and len(tokens) >= 4:
                entry["content"] = self.decode_terminal_text_argument(" ".join(tokens[3:]))
                self.set_terminal_filesystem_entry(state, entry)
                return {"output": "File updated.", "succeeded": True, "stop_chain": False}
            return {"output": "The syntax of the command is incorrect.", "succeeded": False, "stop_chain": False}

        return None

    def terminal_segment_response(self, question, state, raw_command, input_data=None):
        segment_body, input_target = self.parse_terminal_input_redirection(raw_command)
        segment_input = input_data
        if input_target is not None:
            if not self.filesystem_enabled(state):
                return {"output": "The system cannot find the file specified.", "succeeded": False, "stop_chain": False}
            matches = self.expand_terminal_glob(state, input_target, question, expected_type="file")
            if not matches:
                return {"output": "The system cannot find the file specified.", "succeeded": False, "stop_chain": False}
            segment_input = "\n".join(match.get("content", "") for match in matches)

        builtin_output = self.terminal_builtin_response(question, state, segment_body, input_data=segment_input)
        if builtin_output is not None:
            return builtin_output

        normalized_segment = self.normalize_terminal_command(segment_body)
        for rule in question.get("terminal_actions", []):
            if not self.terminal_rule_matches(rule, normalized_segment):
                continue
            if not self.terminal_conditions_met(question, state, rule.get("when", {})):
                continue
            self.apply_terminal_effects(state, rule.get("effects", {}))
            return {"output": rule.get("output", ""), "succeeded": True, "stop_chain": False}

        command_output = question.get("terminal_commands", {}).get(normalized_segment)
        if command_output is not None:
            return {"output": command_output, "succeeded": True, "stop_chain": False}

        return {
            "output": question.get(
                "terminal_unknown_output",
                "Simulation note: that command does not reveal additional evidence in this scenario.",
            ),
            "succeeded": False,
            "stop_chain": False,
        }

    def terminal_command_response(self, question, state, raw_command):
        outputs = []
        succeeded = True
        chain_segments = self.split_terminal_unquoted(raw_command, "&&") if raw_command else []
        if not chain_segments:
            chain_segments = [raw_command]

        for chain_segment in chain_segments:
            command_body, redirect_target, append = self.parse_terminal_output_redirection(chain_segment)
            pipeline_segments = self.split_terminal_unquoted(command_body, "|") if command_body else []
            if not pipeline_segments:
                pipeline_segments = [command_body] if command_body else []

            output = None
            result = {"output": "", "succeeded": True, "stop_chain": False}
            for pipeline_segment in pipeline_segments:
                result = self.terminal_segment_response(question, state, pipeline_segment, input_data=output)
                output = result.get("output", "")
                if not result.get("succeeded", True) or result.get("stop_chain"):
                    break

            output = "" if output is None else output
            if redirect_target is not None and result.get("succeeded", True) and not result.get("stop_chain"):
                if not self.filesystem_enabled(state):
                    result = {"output": "The system cannot find the path specified.", "succeeded": False, "stop_chain": False}
                else:
                    target_path = self.normalize_terminal_path(redirect_target, state, question)
                    if not self.write_terminal_file(state, target_path, output, append=append):
                        result = {
                            "output": "The system cannot find the path specified.",
                            "succeeded": False,
                            "stop_chain": False,
                        }
                    else:
                        output = ""

            if output:
                outputs.append(output)

            if not result.get("succeeded", True) or result.get("stop_chain"):
                succeeded = result.get("succeeded", True)
                break

        return {"output": "\n".join(outputs), "succeeded": succeeded}

    def terminal_output_for_command(self, question, state, raw_command):
        return self.terminal_command_response(question, state, raw_command)["output"]

    def expand_terminal_command_history(self, commands):
        expanded = []
        for raw_command in commands:
            for segment in self.split_terminal_unquoted(raw_command, "&&"):
                normalized_segment = self.normalize_terminal_command(segment)
                if normalized_segment:
                    expanded.append(normalized_segment)
        return expanded

    def simulate_terminal_session(self, question, selected):
        state = self.build_terminal_initial_state(question)
        commands = selected.get("commands", []) if isinstance(selected, dict) else []
        transcript = []
        for raw_command in commands:
            prompt = self.terminal_prompt_for_state(question, state)
            output = self.terminal_output_for_command(question, state, raw_command)
            transcript.append((prompt, raw_command, output))
        return transcript, state

    def terminal_state_progress(self, question, state):
        required_state = question.get("required_terminal_state", {})
        if not required_state:
            return 0.0
        matched = sum(
            1
            for path, expected in required_state.items()
            if self.terminal_condition_matches(question, state, path, expected)
        )
        return matched / len(required_state)

    def terminal_requirement_matches(self, requirement, normalized_command):
        if isinstance(requirement, str):
            return self.normalize_terminal_command(requirement) == normalized_command
        if isinstance(requirement, dict):
            return self.terminal_rule_matches(requirement, normalized_command)
        return False

    def describe_terminal_requirement(self, requirement):
        if isinstance(requirement, str):
            return requirement
        if isinstance(requirement, dict):
            return (
                requirement.get("label")
                or requirement.get("match")
                or requirement.get("prefix")
                or requirement.get("contains")
                or requirement.get("regex")
                or "Scenario-specific command"
            )
        return "Scenario-specific command"

    def terminal_task_status_text(self, question, selected):
        parts = []
        if question.get("required_terminal_state"):
            _transcript, state = self.simulate_terminal_session(question, selected)
            editor = self.get_terminal_editor(state)
            if editor is not None:
                dirty_text = "unsaved changes" if editor.get("dirty") else "saved"
                parts.append(f"Editor: {ntpath.basename(editor['path'])} ({dirty_text})")
            progress = self.terminal_state_progress(question, state)
            if progress >= 0.999:
                parts.append("Task status: completed")
            else:
                parts.append(f"Task status: in progress ({round(progress * 100)}%)")
        if self.terminal_has_final_choice(question):
            final_choice = selected.get("final_choice") if isinstance(selected, dict) else None
            if final_choice is None:
                parts.append("Final response: not selected")
            else:
                parts.append("Final response: selected")
        return " | ".join(parts) if parts else "Run commands to work the scenario."

    def terminal_is_response_complete(self, question, selected):
        if not isinstance(selected, dict):
            return False
        _transcript, state = self.simulate_terminal_session(question, selected)
        state_complete = not question.get("required_terminal_state") or self.terminal_state_progress(question, state) >= 0.999
        if self.terminal_has_final_choice(question):
            return state_complete and selected.get("final_choice") is not None
        return state_complete

    def score_terminal_response(self, question, selected):
        if not isinstance(selected, dict):
            return 0.0

        normalized_commands = self.expand_terminal_command_history(selected.get("commands", []))
        _transcript, state = self.simulate_terminal_session(question, selected)
        required_commands = question.get("required_commands", [])
        if required_commands:
            matched = sum(
                1
                for requirement in required_commands
                if any(self.terminal_requirement_matches(requirement, command) for command in normalized_commands)
            )
            diagnostic_progress = matched / len(required_commands)
        else:
            diagnostic_progress = 0.0

        if question.get("required_terminal_state"):
            state_progress = self.terminal_state_progress(question, state)
            if not self.terminal_has_final_choice(question):
                if state_progress >= 0.999:
                    return 1.0
                diagnostic_credit = 0.25 * diagnostic_progress
                state_credit = 0.75 * state_progress
                final_credit = 0.0
            else:
                if state_progress >= 0.999 and selected.get("final_choice") == question["answer"]:
                    return 1.0
                diagnostic_credit = 0.2 * diagnostic_progress
                state_credit = 0.5 * state_progress
                final_credit = 0.3 if selected.get("final_choice") == question["answer"] else 0.0
        else:
            diagnostic_credit = 0.5 * diagnostic_progress
            state_credit = 0.0
            final_credit = 0.5 if self.terminal_has_final_choice(question) and selected.get("final_choice") == question["answer"] else 0.0
        return min(1.0, diagnostic_credit + state_credit + final_credit)

    def format_terminal_selected_answer(self, question, selected):
        commands = selected.get("commands", []) if isinstance(selected, dict) else []
        final_choice = selected.get("final_choice") if isinstance(selected, dict) else None
        command_text = "\n".join(f"- {command}" for command in commands) if commands else "- No commands run"
        outcome_text = ""
        if question.get("required_terminal_state"):
            _transcript, state = self.simulate_terminal_session(question, selected)
            outcome_text = (
                "\nTerminal task outcome: "
                + ("Completed" if self.terminal_state_progress(question, state) >= 0.999 else "Not completed")
            )
        if self.terminal_has_final_choice(question):
            final_text = "No final choice selected" if final_choice is None else question["options"][final_choice]
            return f"Commands run:\n{command_text}\nFinal choice: {final_text}{outcome_text}"
        return f"Commands run:\n{command_text}{outcome_text}"

    def format_terminal_correct_answer(self, question):
        required = question.get("required_commands", [])
        required_text = "\n".join(f"- {self.describe_terminal_requirement(command)}" for command in required) if required else "- None specified"
        outcome_text = ""
        if question.get("required_terminal_state"):
            outcome_text = (
                "\nRequired terminal outcome:\n"
                + question.get(
                    "terminal_outcome",
                    "Reach the expected post-remediation system state before choosing the best answer.",
                )
            )
        if self.terminal_has_final_choice(question):
            return f"Required diagnostic commands:\n{required_text}\nBest answer: {question['options'][question['answer']]}{outcome_text}"
        return f"Required diagnostic commands:\n{required_text}{outcome_text}"
