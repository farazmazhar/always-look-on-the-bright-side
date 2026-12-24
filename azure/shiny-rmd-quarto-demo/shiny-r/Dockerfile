# r2u provides CRAN packages as Ubuntu binaries, so nothing is compiled.
FROM docker.io/rocker/r2u:24.04
RUN apt-get update -qq && apt-get install -y --no-install-recommends r-cran-shiny \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY app.R .
EXPOSE 3838
USER nobody
CMD ["Rscript", "-e", "shiny::runApp('/app', host = '0.0.0.0', port = 3838)"]
