library(shiny)

ui <- fluidPage(
  titlePanel("Shiny for R"),
  sliderInput("n", "n", min = 1, max = 100, value = 10),
  textOutput("result")
)

server <- function(input, output, session) {
  output$result <- renderText({
    sprintf("%s computed on the server: %d squared is %d",
            R.version.string, input$n, input$n^2)
  })
}

shinyApp(ui, server)
