import csv
import os
from pathlib import Path
import tempfile
from typing import Iterable, Iterator, TextIO

Cell = str | int


class InputError(ValueError):
    """A source file cannot be reconciled without guessing."""


def read_rows(
    path: Path, columns: tuple[str, ...]
) -> Iterator[tuple[int, dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = [name.strip() for name in next(reader, [])]
            if not header:
                raise InputError(f"{path.name}: missing header")
            if len(header) != len(set(header)) or "" in header:
                raise InputError(f"{path.name}: empty or duplicate column name")
            missing = [name for name in columns if name not in header]
            if missing:
                raise InputError(f"{path.name}: missing columns {', '.join(missing)}")
            index = {name: header.index(name) for name in columns}

            for cells in reader:
                if not cells or all(not cell.strip() for cell in cells):
                    continue
                line = reader.line_num
                if len(cells) != len(header):
                    raise InputError(f"{path.name}:{line}: wrong number of columns")
                fields = {name: cells[position].strip() for name, position in index.items()}
                if any(not fields[name] for name in columns):
                    raise InputError(f"{path.name}:{line}: required field is blank")
                yield line, fields
        except csv.Error as exc:
            raise InputError(f"{path.name}:{reader.line_num}: malformed CSV") from exc


def quantity(value: str, path: Path, line: int, *, allow_zero: bool = False) -> int:
    message = "quantity must be a whole number"
    if not value.isascii() or not value.isdecimal():
        raise InputError(f"{path.name}:{line}: {message}")
    try:
        number = int(value)
    except ValueError as exc:
        raise InputError(f"{path.name}:{line}: {message} within Python's digit limit") from exc
    if number == 0 and not allow_zero:
        raise InputError(f"{path.name}:{line}: quantity must be positive")
    return number


def spreadsheet_cell(value: Cell) -> Cell:
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(stream: TextIO, header: tuple[str, ...], rows: Iterable[tuple[Cell, ...]]) -> None:
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows(tuple(spreadsheet_cell(cell) for cell in row) for row in rows)


def write_report(
    path: Path, sources: tuple[Path, ...], header: tuple[str, ...],
    rows: Iterable[tuple[Cell, ...]],
) -> None:
    for source in sources:
        if path.resolve() == source.resolve() or (path.exists() and path.samefile(source)):
            raise InputError("the report path points to an input file")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise InputError("the report path must be a regular file")

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as stream:
            temporary_path = Path(stream.name)
            write_csv(stream, header, rows)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
