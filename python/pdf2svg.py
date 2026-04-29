"""Convert PDF pages to SVG using Cairo and Poppler.

Usage:
    pdf2svg input.pdf output.svg              # first page
    pdf2svg input.pdf output.svg 3            # page 3
    pdf2svg input.pdf output.svg all          # all pages
    pdf2svg input.pdf output_{page}.svg all   # all pages with named outputs
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import cairo
import gi
import typer

gi.require_version("Poppler", "0.18")
from gi.repository import Poppler  # noqa: E402  # type: ignore

app = typer.Typer()


def _parse_page_range(spec: str, page_count: int) -> list[int]:
    """Parse a page range spec like '1,3-5' into 0-based page indices."""
    indices: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                start = int(a) - 1
                end = int(b) - 1
            except ValueError:
                raise typer.BadParameter(f"Invalid page range: {part}")
            if start < 0 or end >= page_count or start > end:
                raise typer.BadParameter(f"Invalid page range: {part}")
            indices.update(range(start, end + 1))
        else:
            try:
                n = int(part) - 1
            except ValueError:
                raise typer.BadParameter(f"Invalid page number: {part}")
            if n < 0 or n >= page_count:
                raise typer.BadParameter(f"Page out of range: {part}")
            indices.add(n)
    return sorted(indices)


def _parse_hex_color(value: str) -> tuple[float, float, float]:
    """Parse a hex color string like '#ffffff' into (r, g, b) in 0..1 range."""
    value = value.lstrip("#")
    if len(value) != 6:
        raise typer.BadParameter("Color must be in #rrggbb or rrggbb format")
    r = int(value[0:2], 16) / 255.0
    g = int(value[2:4], 16) / 255.0
    b = int(value[4:6], 16) / 255.0
    return r, g, b


def convert_page(
    page: Poppler.Page,
    svg_path: Path,
    *,
    scale: float,
    background: tuple[float, float, float] | None = None,
) -> int:
    """Render a single PDF page to an SVG file.

    Returns 0 on success, -1 on error.
    """
    width, height = page.get_size()

    surface = cairo.SVGSurface(str(svg_path), width * scale, height * scale)
    surface.set_document_unit(cairo.SVG_UNIT_PT)

    ctx = cairo.Context(surface)
    ctx.scale(scale, scale)

    if background is not None:
        ctx.set_source_rgb(*background)
        ctx.rectangle(0, 0, width, height)
        ctx.fill()

    page.render_for_printing(ctx)

    surface.finish()
    return 0


@app.command()
def main(
    input_pdf: Annotated[
        Path,
        typer.Argument(
            exists=True,
            file_okay=True,
            dir_okay=False,
            readable=True,
            help="Input PDF file",
        ),
    ],
    output_svg: Annotated[
        str,
        typer.Argument(
            help="Output SVG filename (use {page} placeholder for multi-page)",
        ),
    ],
    page: Annotated[
        str | None,
        typer.Argument(
            help="Page label, 'all', or range like '1,3-5' (default: first page)",
        ),
    ] = None,
    scale: Annotated[
        float,
        typer.Option(help="Scale factor for output dimensions"),
    ] = 1.5,
    background: Annotated[
        str | None,
        typer.Option(
            help="Background color in hex format (e.g. '#ffffff'). Default: transparent.",
        ),
    ] = None,
) -> None:
    """Convert PDF pages to SVG."""
    uri = f"file://{input_pdf.resolve()}"

    doc = Poppler.Document.new_from_file(uri)
    if doc is None:
        typer.echo("Unable to open PDF file.", err=True)
        raise typer.Exit(code=3)

    bg = _parse_hex_color(background) if background else None

    errors = 0

    if page is None:
        pg = doc.get_page(0)
        if pg is None:
            typer.echo("Page does not exist.", err=True)
            raise typer.Exit(code=1)
        errors = convert_page(pg, Path(output_svg), scale=scale, background=bg)

    elif page.lower() == "all":
        page_count = doc.get_n_pages()
        for i in range(page_count):
            svg_name = Path(output_svg.format(page=i + 1))
            pg = doc.get_page(i)
            cur = convert_page(pg, svg_name, scale=scale, background=bg)
            if cur:
                errors = -1

    elif "," in page or "-" in page:
        page_count = doc.get_n_pages()
        indices = _parse_page_range(page, page_count)
        for i in indices:
            svg_name = Path(output_svg.format(page=i + 1))
            pg = doc.get_page(i)
            cur = convert_page(pg, svg_name, scale=scale, background=bg)
            if cur:
                errors = -1

    else:
        pg = doc.get_page_by_label(page)
        if pg is None:
            typer.echo(f"Page '{page}' does not exist.", err=True)
            raise typer.Exit(code=1)
        errors = convert_page(pg, Path(output_svg), scale=scale, background=bg)

    if errors:
        raise typer.Exit(code=4)


if __name__ == "__main__":
    app()
