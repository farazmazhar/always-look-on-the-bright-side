import platform

from shiny import App, render, ui

app_ui = ui.page_fluid(
    ui.h2("Shiny for Python"),
    ui.input_slider("n", "n", min=1, max=100, value=10),
    ui.output_text("result"),
)


def server(input, output, session):
    @render.text
    def result():
        n = input.n()
        return f"Python {platform.python_version()} computed on the server: {n} squared is {n**2}"


app = App(app_ui, server)
