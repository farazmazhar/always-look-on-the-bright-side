FROM docker.io/rocker/r2u:24.04
ARG QUARTO_VERSION=1.11.10
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
        curl ca-certificates pandoc r-cran-rmarkdown \
        python3-ipykernel python3-nbclient python3-nbformat python3-yaml python3-matplotlib \
        jupyter-client \
    && curl -fsSLo /tmp/quarto.deb "https://github.com/quarto-dev/quarto-cli/releases/download/v${QUARTO_VERSION}/quarto-${QUARTO_VERSION}-linux-amd64.deb" \
    && dpkg -i /tmp/quarto.deb \
    && rm -rf /tmp/quarto.deb /var/lib/apt/lists/*
WORKDIR /docs
COPY . .
CMD ["sh", "render.sh"]
