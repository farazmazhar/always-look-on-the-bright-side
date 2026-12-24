#!/bin/sh
set -eu
Rscript -e 'rmarkdown::render("rmarkdown.Rmd")'
quarto render quarto-r.qmd
quarto render quarto-python.qmd
cp ./*.html /out/
