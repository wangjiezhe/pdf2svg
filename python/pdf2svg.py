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


def convert_page(page: Poppler.Page, svg_path: Path, *, scale: float) -> int:
    """Render a single PDF page to an SVG file.

    Returns 0 on success, -1 on error.
    """
    width, height = page.get_size()

    surface = cairo.SVGSurface(str(svg_path), width * scale, height * scale)
    surface.set_document_unit(cairo.SVG_UNIT_PT)

    ctx = cairo.Context(surface)
    ctx.scale(scale, scale)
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
            help="Page number/label, or 'all' for all pages (default: first page)",
        ),
    ] = None,
    scale: Annotated[
        float,
        typer.Option(help="Scale factor for output dimensions"),
    ] = 1.5,
) -> None:
    """Convert PDF pages to SVG."""
    uri = f"file://{input_pdf.resolve()}"

    doc = Poppler.Document.new_from_file(uri)
    if doc is None:
        typer.echo("Unable to open PDF file.", err=True)
        raise typer.Exit(code=3)

    errors = 0

    if page is None:
        pg = doc.get_page(0)
        if pg is None:
            typer.echo("Page does not exist.", err=True)
            raise typer.Exit(code=1)
        errors = convert_page(pg, Path(output_svg), scale=scale)

    elif page.lower() == "all":
        page_count = doc.get_n_pages()
        for i in range(page_count):
            svg_name = Path(output_svg.format(page=i + 1))
            pg = doc.get_page(i)
            cur = convert_page(pg, svg_name, scale=scale)
            if cur:
                errors = -1

    else:
        pg = doc.get_page_by_label(page)
        if pg is None:
            typer.echo(f"Page '{page}' does not exist.", err=True)
            raise typer.Exit(code=1)
        errors = convert_page(pg, Path(output_svg), scale=scale)

    if errors:
        raise typer.Exit(code=4)


if __name__ == "__main__":
    app()
