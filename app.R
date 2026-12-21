library(shiny)
library(bslib)
library(plotly)

source(file.path("R", "dashboard_data.R"))
dashboard_data <- load_dashboard_data(".")

format_eur <- function(value) {
  if (length(value) == 0 || is.na(value) || !is.finite(value)) {
    return("Unavailable")
  }
  paste0(
    "€",
    formatC(value, format = "f", digits = 2, big.mark = ",", decimal.mark = ".")
  )
}

format_percent <- function(value) {
  if (is.na(value)) {
    return("Unavailable")
  }
  paste0(formatC(value, format = "f", digits = 0), "%")
}

latest_row <- function(data, date_column) {
  data[which.max(data[[date_column]]), , drop = FALSE]
}

series_labels <- c(
  pig = "Class E pig price",
  wheat = "Feed wheat",
  barley = "Feed barley"
)

ui <- page_sidebar(
  title = "Pig market brief",
  theme = bs_theme(version = 5, bootswatch = "flatly", primary = "#176B73"),
  sidebar = sidebar(
    width = 300,
    title = "Explore the data",
    selectInput(
      "market_series",
      "Price series",
      choices = c(
        "Class E pig price" = "pig",
        "Feed wheat" = "wheat",
        "Feed barley" = "barley"
      ),
      selected = "pig"
    ),
    dateRangeInput(
      "price_dates",
      "Historical date range",
      start = max(
        min(dashboard_data$pig$week_start),
        max(dashboard_data$pig$week_start) - 365 * 3
      ),
      end = max(dashboard_data$pig$week_start),
      min = min(dashboard_data$pig$week_start),
      max = max(dashboard_data$pig$week_start),
      format = "yyyy-mm-dd",
      separator = " to "
    ),
    checkboxGroupInput(
      "forecast_horizons",
      "Forecast horizons",
      choices = c("1 week" = 1, "4 weeks" = 4, "8 weeks" = 8, "12 weeks" = 12),
      selected = as.character(dashboard_data$forecast$weeks_ahead)
    ),
    tags$hr(),
    tags$small(
      "Price data are Belgian national series, not Flanders-only figures."
    )
  ),
  tags$div(
    class = "dashboard-intro",
    tags$p(
      class = "lead",
      "Weekly prices, the grain purchasing signal and model ranges in one place."
    ),
    tags$p(
      class = "scope-note",
      "Belgium-wide market data, not Flanders-only figures."
    )
  ),
  layout_column_wrap(
    width = 1 / 3,
    fill = FALSE,
    fillable = FALSE,
    card(
      class = "metric-card",
      card_body(
        tags$div(class = "metric-label", "Latest selected price"),
        uiOutput("latest_price"),
        uiOutput("latest_price_date")
      )
    ),
    card(
      class = "metric-card",
      card_body(
        tags$div(class = "metric-label", "Latest price-grain signal"),
        uiOutput("latest_signal"),
        uiOutput("signal_context")
      )
    ),
    card(
      class = "metric-card",
      card_body(
        uiOutput("forecast_metric_label"),
        uiOutput("forecast_metric"),
        uiOutput("forecast_metric_date")
      )
    )
  ),
  layout_columns(
    col_widths = c(6, 6),
    fill = FALSE,
    fillable = FALSE,
    card(
      card_header("Market price trend"),
      tags$p(
        class = "chart-note",
        "Choose one series at a time: pig meat is EUR/100 kg; feed grain is EUR/tonne."
      ),
      plotlyOutput("market_plot", height = "330px")
    ),
    card(
      card_header("Price-grain signal"),
      tags$p(
        class = "chart-note",
        "Kilos of the 50/50 wheat-barley grain measure per kg of pig meat; ",
        "the dashed line is the full-history median."
      ),
      plotlyOutput("signal_plot", height = "330px")
    )
  ),
  card(
    card_header("Class E forecast and uncertainty"),
    tags$p(
      class = "chart-note",
      "Low/high bands are 80th-percentile historical-error ranges, not guarantees. ",
      "Coverage is backtest evidence, not a promise of future accuracy."
    ),
    plotlyOutput("forecast_plot", height = "330px")
  ),
  tags$style(HTML("
    .dashboard-intro { padding: 1.15rem 1.35rem .5rem; }
    .dashboard-intro .lead { font-size: 1.25rem; font-weight: 650; margin-bottom: .35rem; }
    .scope-note, .chart-note { color: #52616b; font-size: .9rem; }
    .chart-note { margin: .25rem 1rem .5rem; min-height: 2.5rem; }
    .metric-card { min-height: 128px; border-top: 3px solid #176B73; }
    .metric-label { color: #52616b; font-size: .82rem; font-weight: 650; text-transform: uppercase; letter-spacing: .04em; }
    .metric-value { color: #173c4b; font-size: 1.7rem; font-weight: 700; line-height: 1.25; }
    .forecast-value { font-size: 1.35rem; }
    .metric-detail { color: #52616b; font-size: .82rem; margin-top: .25rem; }
  "))
)

server <- function(input, output, session) {
  selected_historical_dates <- reactive({
    req(input$price_dates)
    as.Date(input$price_dates)
  })

  market_series <- reactive({
    selected <- selected_historical_dates()
    feed_dates <- dashboard_data$feed$week_start
    data <- if (identical(input$market_series, "pig")) {
      data.frame(
        week_start = dashboard_data$pig$week_start,
        value = dashboard_data$pig$price_eur,
        label = "Class E pig price",
        unit = "EUR/100 kg"
      )
    } else if (identical(input$market_series, "wheat")) {
      data.frame(
        week_start = feed_dates,
        value = dashboard_data$feed[["Feed wheat"]],
        label = "Feed wheat",
        unit = "EUR/tonne"
      )
    } else {
      data.frame(
        week_start = feed_dates,
        value = dashboard_data$feed[["Feed barley"]],
        label = "Feed barley",
        unit = "EUR/tonne"
      )
    }
    data[data$week_start >= selected[1] & data$week_start <= selected[2], , drop = FALSE]
  })

  selected_forecasts <- reactive({
    horizons <- suppressWarnings(as.numeric(input$forecast_horizons))
    dashboard_data$forecast[
      dashboard_data$forecast$weeks_ahead %in% horizons,
      ,
      drop = FALSE
    ]
  })

  output$latest_price <- renderUI({
    data <- market_series()
    data <- data[!is.na(data$value), , drop = FALSE]
    if (nrow(data) == 0) {
      return(tags$div(class = "metric-value", "No observations"))
    }
    latest <- latest_row(data, "week_start")
    tags$div(class = "metric-value", format_eur(latest$value))
  })

  output$latest_price_date <- renderUI({
    data <- market_series()
    data <- data[!is.na(data$value), , drop = FALSE]
    if (nrow(data) == 0) {
      return(tags$div(class = "metric-detail", "No non-missing value in this range"))
    }
    latest <- latest_row(data, "week_start")
    tags$div(
      class = "metric-detail",
      paste(series_labels[[input$market_series]], "on", format(latest$week_start, "%d %b %Y"))
    )
  })

  output$latest_signal <- renderUI({
    data <- dashboard_data$signal
    dates <- selected_historical_dates()
    data <- data[
      data$week_start >= dates[1] &
        data$week_start <= dates[2] &
        !is.na(data$signal),
      ,
      drop = FALSE
    ]
    if (nrow(data) == 0) {
      return(tags$div(class = "metric-value", "Unavailable"))
    }
    latest <- latest_row(data, "week_start")
    tags$div(
      class = "metric-value",
      paste0(formatC(latest$signal, format = "f", digits = 2), " kg/kg")
    )
  })

  output$signal_context <- renderUI({
    dates <- selected_historical_dates()
    data <- dashboard_data$signal
    data <- data[
      data$week_start >= dates[1] &
        data$week_start <= dates[2] &
        !is.na(data$signal),
      ,
      drop = FALSE
    ]
    if (nrow(data) == 0) {
      return(tags$div(class = "metric-detail", "No complete signal weeks in this range"))
    }
    latest <- latest_row(data, "week_start")
    median_value <- stats::median(dashboard_data$signal$signal, na.rm = TRUE)
    tags$div(
      class = "metric-detail",
      paste0(
        "On ", format(latest$week_start, "%d %b %Y"),
        "; full-history median ", formatC(median_value, format = "f", digits = 2)
      )
    )
  })

  output$forecast_metric_label <- renderUI({
    data <- selected_forecasts()
    if (nrow(data) == 0) {
      return(tags$div(class = "metric-label", "Selected forecast"))
    }
    horizon <- max(data$weeks_ahead)
    tags$div(class = "metric-label", paste(horizon, "week forecast"))
  })

  output$forecast_metric <- renderUI({
    data <- selected_forecasts()
    if (nrow(data) == 0) {
      return(tags$div(class = "metric-value", "No horizon selected"))
    }
    latest <- data[which.max(data$weeks_ahead), , drop = FALSE]
    tags$div(
      class = "metric-value forecast-value",
      paste0(format_eur(latest$forecast), " (", format_eur(latest$low), "–", format_eur(latest$high), ")")
    )
  })

  output$forecast_metric_date <- renderUI({
    data <- selected_forecasts()
    if (nrow(data) == 0) {
      return(tags$div(class = "metric-detail", "Select one or more horizons"))
    }
    latest <- data[which.max(data$weeks_ahead), , drop = FALSE]
    tags$div(
      class = "metric-detail",
      paste0(
        format(latest$week_start, "%d %b %Y"),
        "; latest-year backtest coverage ",
        format_percent(latest[["inside_last_year_%"]])
      )
    )
  })

  output$market_plot <- renderPlotly({
    data <- market_series()
    validate(need(nrow(data) > 0, "No observations in the selected date range."))
    first <- data[which(!is.na(data$value))[1], , drop = FALSE]
    plot <- plot_ly(
      data,
      x = ~week_start,
      y = ~value,
      type = "scatter",
      mode = "lines",
      name = first$label,
      line = list(color = "#176B73", width = 2),
      connectgaps = FALSE
    )
    layout(
      plot,
      xaxis = list(title = "Week starting", rangeslider = list(visible = FALSE)),
      yaxis = list(title = first$unit),
      margin = list(l = 65, r = 20, b = 50, t = 20)
    )
  })

  output$signal_plot <- renderPlotly({
    dates <- selected_historical_dates()
    data <- dashboard_data$signal
    data <- data[
      data$week_start >= dates[1] & data$week_start <= dates[2],
      ,
      drop = FALSE
    ]
    validate(need(nrow(data) > 0, "No signal observations in the selected date range."))
    median_value <- stats::median(dashboard_data$signal$signal, na.rm = TRUE)
    plot <- plot_ly(
      data,
      x = ~week_start,
      y = ~signal,
      type = "scatter",
      mode = "lines",
      name = "Price-grain signal",
      line = list(color = "#176B73", width = 2),
      connectgaps = FALSE
    )
    plot <- add_lines(
      plot,
      x = range(data$week_start),
      y = c(median_value, median_value),
      name = "Full-history median",
      line = list(color = "#D99000", dash = "dash", width = 2),
      inherit = FALSE
    )
    layout(
      plot,
      xaxis = list(title = "Week starting", rangeslider = list(visible = FALSE)),
      yaxis = list(title = "kg grain per kg pig meat"),
      margin = list(l = 65, r = 20, b = 50, t = 20)
    )
  })

  output$forecast_plot <- renderPlotly({
    data <- selected_forecasts()
    validate(need(nrow(data) > 0, "Select at least one forecast horizon."))
    horizon_ticks <- sort(unique(dashboard_data$forecast$weeks_ahead))
    data$hover_text <- paste0(
      data$weeks_ahead, "-week horizon<br>",
      "Forecast week: ", format(data$week_start, "%d %b %Y"),
      "<br>Point: ", vapply(data$forecast, format_eur, character(1)),
      "<br>Range: ", vapply(data$low, format_eur, character(1)),
      " to ", vapply(data$high, format_eur, character(1)),
      "<br>Latest-year coverage: ",
      vapply(data[["inside_last_year_%"]], format_percent, character(1))
    )
    caps <- data.frame(
      x = rep(data$weeks_ahead, 2),
      y = c(data$low, data$high),
      x_start = rep(data$weeks_ahead - 0.12, 2),
      x_end = rep(data$weeks_ahead + 0.12, 2)
    )
    plot <- plot_ly()
    plot <- add_segments(
      plot,
      data = data,
      x = ~weeks_ahead,
      xend = ~weeks_ahead,
      y = ~low,
      yend = ~high,
      name = "80th-percentile error range",
      line = list(color = "#8CBABD", width = 5),
      hoverinfo = "skip"
    )
    plot <- add_segments(
      plot,
      data = caps,
      x = ~x_start,
      xend = ~x_end,
      y = ~y,
      yend = ~y,
      name = "Range bounds",
      showlegend = FALSE,
      line = list(color = "#176B73", width = 2),
      hoverinfo = "skip"
    )
    plot <- add_lines(
      plot,
      data = data,
      x = ~weeks_ahead,
      y = ~forecast,
      name = "Forecast point",
      line = list(color = "#176B73", width = 2)
    )
    plot <- add_markers(
      plot,
      data = data,
      x = ~weeks_ahead,
      y = ~forecast,
      text = ~hover_text,
      hovertemplate = "%{text}<extra></extra>",
      name = "Forecast point",
      showlegend = FALSE,
      marker = list(color = "#176B73", size = 8)
    )
    layout(
      plot,
      xaxis = list(
        title = "Forecast horizon (weeks ahead)",
        tickmode = "array",
        tickvals = horizon_ticks,
        ticktext = ifelse(
          horizon_ticks == 1,
          "1 week",
          paste(horizon_ticks, "weeks")
        ),
        range = c(min(data$weeks_ahead) - 0.5, max(data$weeks_ahead) + 0.5)
      ),
      yaxis = list(title = "EUR/100 kg"),
      margin = list(l = 65, r = 20, b = 50, t = 20)
    )
  })

}

shinyApp(ui = ui, server = server)
