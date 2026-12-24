library(shiny)
library(bslib)
library(plotly)

source(file.path("R", "dashboard_data.R"))
source(file.path("R", "dashboard_intelligence.R"))
source(file.path("R", "dashboard_weather.R"))
load_snapshot <- function() {
  d <- load_market_dashboard(".")
  d$weather <- load_dashboard_weather(".")
  d
}
initial <- load_snapshot()
green <- "#23634E"
gold <- "#B37A2B"
ink <- "#203D36"
muted <- "#61746C"

fmt <- function(x, digits=2) {
  if (length(x)!=1L || !is.finite(x)) return("Unavailable")
  formatC(x, format="f", digits=digits, big.mark=",", decimal.mark=".")
}
eur <- function(x) paste0("€",fmt(x))
pct <- function(x) paste0(fmt(x,1), "%")
signed_pct <- function(x) sprintf("%+.1f%%", x)
week_label <- function(x) format(as.Date(x), "%d %b %Y")

panel <- function(title, subtitle=NULL, ...) {
  div(class="market-panel", div(class="panel-heading", tags$h2(title),
      if (!is.null(subtitle)) tags$p(class="panel-subtitle",subtitle)), ...)
}
metric <- function(label, value, unit, detail, tone="neutral") {
  div(class=paste("market-metric",tone), div(class="metric-label",label),
      div(class="metric-value",value), div(class="metric-unit",unit),
      div(class="metric-detail",detail))
}
note <- function(text, tone="neutral") div(class=paste("market-note",tone), text)
latest_metric <- function(data, column, label, unit) {
  row <- last_available(data,column)
  if (is.null(row)) return(metric(label,"Unavailable",unit,"No observed value"))
  metric(label,eur(row[[column]][1]),unit,paste("Week of",week_label(row$week_start[1])))
}
plot_style <- function(p, x_title=NULL, y_title=NULL, legend=TRUE) {
  p <- plotly::layout(p, paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
      font=list(family="Arial, sans-serif",color=ink,size=12),
      xaxis=list(title=x_title,gridcolor="#E9EDE8",automargin=TRUE),
      yaxis=list(title=y_title,gridcolor="#E9EDE8",automargin=TRUE),
      margin=list(l=60,r=22,t=18,b=55), showlegend=legend,
      legend=list(orientation="h",x=0,y=-.24,bgcolor="rgba(0,0,0,0)"))
  plotly::config(p, displaylogo=FALSE, responsive=TRUE,
                 modeBarButtonsToRemove=c("lasso2d","select2d","autoScale2d"))
}

ui <- fluidPage(
  theme=bs_theme(version=5,primary=green,bg="#F5F5EF",fg=ink),
  tags$head(tags$meta(name="viewport",content="width=device-width, initial-scale=1"),
            tags$link(rel="stylesheet",href="dashboard.css")),
  div(class="market-app",
      tags$header(class="market-header",
        div(class="brand", div(class="brand-mark",icon("chart-line")),
            div(tags$h1("Flemish Pig Market Intelligence"),
                tags$p("Belgian national prices · Forecast reliability · Feed-cost risk · Weather"))),
        div(class="header-status",uiOutput("snapshot_badge"))),
      tabsetPanel(id="section",type="pills",selected="overview",
        tabPanel("Overview",value="overview",
          div(class="section-head",tags$h2("Market overview"),
              tags$p("The latest reported observations, on their own quotation dates.")),
          uiOutput("overview_metrics"),
          uiOutput("overview_insight"),
          div(class="market-grid two",
            panel("Class E price trend","Recent 52 weeks · EUR per 100 kg carcass",
                  plotlyOutput("overview_pig",height="300px")),
            panel("Feed purchasing power","Recent 52 weeks · kg of grain per kg pig meat",
                  plotlyOutput("overview_signal",height="300px"))),
          panel("Latest forecast","Published point forecasts and historical-error ranges",
                uiOutput("overview_forecasts"))),
        tabPanel("Price explorer",value="prices",
          div(class="section-head",tags$h2("Price explorer"),
              tags$p("Explore one price series at a time to keep units comparable.")),
          div(class="market-grid sidebar-layout",
            panel("Filters",NULL,
              selectInput("series","Market series",choices=c("Class E pig price"="pig",
                "Feed wheat"="wheat","Feed barley"="barley"),selected="pig",selectize=FALSE),
              dateRangeInput("price_dates","Quoted week range",
                start=max(min(initial$pig$week_start),max(initial$pig$week_start)-365*3),
                end=max(initial$pig$week_start),min=min(initial$pig$week_start),
                max=max(initial$pig$week_start),format="yyyy-mm-dd",separator=" to "),
              actionButton("price_latest_year","Latest year",class="btn-outline-secondary"),
              tags$hr(),downloadButton("download_prices","Download filtered prices",
                                       class="btn-outline-primary")),
            panel("Historical price series",NULL,uiOutput("explorer_summary"),
                  plotlyOutput("explorer_plot",height="405px")))),
        tabPanel("Forecast & reliability",value="forecast",
          div(class="section-head",tags$h2("Forecast & reliability"),
              tags$p("Compare point-forecast errors and the actual coverage of the uncertainty ranges.")),
          div(class="market-grid controls",
            div(class="market-panel compact",
                selectInput("horizon","Forecast horizon",choices=setNames(dashboard_horizons,
                            paste(dashboard_horizons,"weeks")),selected=4,selectize=FALSE)),
            div(class="market-panel compact",
                selectInput("period","Backtest target window",choices=setNames(names(dashboard_periods),
                  unname(dashboard_periods)),selected="last_52_weeks",selectize=FALSE))),
          uiOutput("forecast_details"),
          panel("Published forecast & uncertainty","Bars show each published range separately; they are not continuous probability bands.",
                plotlyOutput("forecast_plot",height="345px")),
          uiOutput("diagnostic_status"),
          div(class="market-grid two",
            panel("Model comparison","Mean absolute error · EUR per 100 kg; smaller is better",
                  plotlyOutput("accuracy_plot",height="365px")),
            panel("Range calibration","Coverage across horizons; dashed lines indicate nominal targets",
                  plotlyOutput("coverage_plot",height="365px"))),
          div(class="market-grid two",
            panel("Accuracy diagnostics","MAE, RMSE, signed bias and skill against last price",
                  uiOutput("accuracy_table")),
            panel("Interval diagnostics","Directional misses, full mean width and interval score",
                  uiOutput("interval_table"))),
          note("Model comparisons are retrospective and use revised data. No challenger is promoted automatically; the 90% range is sensitivity analysis, not the published range.")),
        tabPanel("Risk lab",value="risk",
          div(class="section-head",tags$h2("Feed-cost risk lab"),
              tags$p("Illustrative changes in pig and grain prices, anchored to their latest complete same-week observation.")),
          uiOutput("risk_reference"),
          div(class="market-grid sidebar-layout",
            panel("Market scenario",NULL,
              sliderInput("pig_shock","Pig price change",-30,30,0,step=1,post="%"),
              sliderInput("grain_shock","Grain price change",-30,30,0,step=1,post="%"),
              div(class="preset-buttons",actionButton("adverse","Adverse −10% / +10%",class="btn-outline-secondary"),
                  actionButton("favorable","Favorable +10% / −10%",class="btn-outline-secondary"),
                  actionButton("reset_risk","Reset",class="btn-outline-secondary")),
              tags$hr(),downloadButton("download_scenario","Download scenario",class="btn-outline-primary")),
            panel("Scenario result",NULL,uiOutput("risk_result"),
                  plotlyOutput("risk_plot",height="300px"))),
          panel("Week 2 stress scenarios","Illustrative fixed shocks already calculated in the verified Python pipeline.",
                uiOutput("preset_table")),
          note("The ratio is purchasing power, not farm profit. Scenarios do not forecast grain prices, estimate shock probabilities or reflect all feeding and operating expenses.","caution")),
        tabPanel("Weather outlook",value="weather",
          div(class="section-head",tags$h2("14-day regional weather outlook"),
              tags$p("Local daily forecasts for three illustrative Flemish locations; not farm-specific conditions.")),
          uiOutput("weather_status"),
          div(class="market-grid controls",
            div(class="market-panel compact",
                selectInput("weather_location","Forecast location",choices=setNames(names(weather_locations),weather_locations),
                            selected="roeselare",selectize=FALSE)),
            div(class="market-panel compact",uiOutput("weather_download_ui"))),
          uiOutput("weather_summary"),
          div(class="market-grid two",
            panel("Daily temperature","Minimum and maximum in °C",plotlyOutput("weather_temperature",height="325px")),
            panel("Daily precipitation","Total precipitation in mm",plotlyOutput("weather_rain",height="325px"))),
          panel("Daily outlook & planning flags","Forecast dates in Europe/Brussels local time",
                uiOutput("weather_table")),
          note("Illustrative planning flags: daily high ≥28°C, low ≤0°C, precipitation ≥15 mm or wind gust ≥60 km/h. These are not official warnings or animal-health thresholds; longer-range forecasts are less certain.","caution"),
          tags$p(class="small-detail", "Forecast data: ",
                 tags$a(href="https://open-meteo.com/",target="_blank",rel="noopener noreferrer","Open-Meteo"),
                 " under ",tags$a(href="https://creativecommons.org/licenses/by/4.0/",target="_blank",rel="noopener noreferrer","CC BY 4.0"),
                 ". Values normalized to daily CSV and planning flags calculated by this app. For official warnings, see ",
                 tags$a(href="https://www.meteo.be/en/",target="_blank",rel="noopener noreferrer","Royal Meteorological Institute of Belgium"),".")),
        tabPanel("Data & downloads",value="data",
          div(class="section-head",tags$h2("Data quality & downloads"),
              tags$p("Check observation dates, inspect gaps and export the loaded snapshot.")),
          panel("Data availability",NULL,uiOutput("quality_table"),uiOutput("data_diag_status"),
            div(class="reload-line",actionButton("reload_data","Reload local snapshot",class="btn-primary"),
                uiOutput("reload_status")),
            tags$p(class="small-detail","The application reads validated pipeline output files. The hosted build receives the latest successfully published snapshot; for a local copy, run the pipeline or unpack a verified artifact.")),
          div(class="market-grid two",
            panel("Export data and reports",NULL,downloadButton("download_forecast","Published forecast CSV",class="btn-outline-primary"),
                  downloadButton("download_signal","Price-grain signal CSV",class="btn-outline-primary"),
                  uiOutput("diagnostic_downloads"), uiOutput("report_downloads")),
            panel("Official sources",NULL,
                  tags$ul(class="source-list",
                    tags$li(tags$a(href="https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/meat/pigmeat-statistics_en",
                                   target="_blank",rel="noopener noreferrer","European Commission Meat Market Observatory")," — Belgian Class E pig prices."),
                    tags$li(tags$a(href="https://agriculture.ec.europa.eu/data-and-analysis/markets/overviews/market-observatories/crops/cereals-statistics_en",
                                   target="_blank",rel="noopener noreferrer","European Commission Crops Market Observatory")," — Brussels feed wheat and barley.")),
                  note("The source data describe Belgium as a whole, not specific Flemish farms. The grain measure is a simple 50/50 wheat-barley price mix."))))
      ),
      tags$footer(class="market-footer","Flemish Pig Price & Weather Brief · Analytical decision support · Belgium")
  )
)

server <- function(input, output, session) {
  data <- reactiveVal(initial)
  reload_message <- reactiveVal("Loaded from local outputs.")
  output$snapshot_badge <- renderUI({
    d <- data()
    div(class="snapshot-badge",span(class="status-dot"),"Local snapshot",
        tags$small(paste("Pig week",week_label(max(d$pig$week_start)))))
  })
  output$overview_metrics <- renderUI({
    d <- data(); r <- d$reference
    div(class="market-grid metrics",
        latest_metric(d$pig,"price_eur","Class E pig price","EUR / 100 kg"),
        latest_metric(d$feed,"Feed wheat","Feed wheat","EUR / tonne"),
        latest_metric(d$feed,"Feed barley","Feed barley","EUR / tonne"),
        if (is.null(r)) metric("Grain purchasing power","Unavailable","kg / kg","No complete week")
        else metric("Grain purchasing power",fmt(r$ratio),"kg grain / kg pig",
                    paste(week_label(r$week),"· Median",fmt(r$median)),
                    if (r$ratio<r$median) "caution" else "positive"))
  })
  output$overview_insight <- renderUI({
    r <- data()$reference
    if (is.null(r)) return(note("Purchasing power is unavailable because no complete price-grain week exists.","caution"))
    delta <- 100*(r$ratio/r$median-1)
    tone <- if (delta<0) "caution" else "positive"
    note(paste0("Grain purchasing power was ",fmt(abs(delta),1),"% ",
                if (delta<0) "below" else if(delta>0) "above" else "from",
                " the full-history median in the week of ",week_label(r$week),
                ". Grain and pig prices have separate reporting calendars."),tone)
  })
  series_plot <- function(d, label, unit) {
    validate(need(nrow(d)>0 && any(is.finite(d$value)),"No observed prices in this range."))
    p <- plot_ly(x=d$week_start,y=d$value,type="scatter",mode="lines",
      name=label,line=list(color=green,width=2.5),connectgaps=FALSE,
      hovertemplate=paste0("%{x|%d %b %Y}<br>%{y:.2f} ",unit,"<extra></extra>"))
    plot_style(p,"Week starting",unit,FALSE)
  }
  output$overview_pig <- renderPlotly({
    d <- tail(series_frame(data(),"pig"),52)
    series_plot(d,"Class E price","EUR/100 kg")
  })
  output$overview_signal <- renderPlotly({
    d <- tail(data()$signal,52); r <- data()$reference
    validate(need(!is.null(r) && any(is.finite(d$signal)),"No complete signal in recent weeks."))
    p <- plot_ly(x=d$week_start,y=d$signal,type="scatter",mode="lines",
                 line=list(color=green,width=2.5),name="Observed ratio",connectgaps=FALSE,
                 hovertemplate="%{x|%d %b %Y}<br>%{y:.2f} kg/kg<extra></extra>")
    p <- add_lines(p,x=range(d$week_start),y=rep(r$median,2),name="Historical median",
                   inherit=FALSE,line=list(color=gold,dash="dash",width=2))
    plot_style(p,"Week starting","kg grain / kg pig")
  })
  simple_table <- function(df) {
    tags$div(class="table-scroll",tags$table(class="market-table",
      tags$thead(tags$tr(lapply(names(df),tags$th))),
      tags$tbody(lapply(seq_len(nrow(df)),function(j) tags$tr(lapply(df[j,,drop=FALSE],
                                                                  function(v) tags$td(as.character(v))))))))
  }
  output$overview_forecasts <- renderUI({
    fc <- data()$forecast
    rows <- data.frame(Horizon=paste(fc$weeks_ahead,"weeks"),
      `Target week`=week_label(fc$week_start),`Point (EUR/100 kg)`=vapply(fc$forecast,eur,""),
      `Published range`=paste(vapply(fc$low,eur,""),"–",vapply(fc$high,eur,"")),
      `Recent coverage`=vapply(fc[["inside_last_year_%"]],pct,""),check.names=FALSE)
    simple_table(rows)
  })
  active_series <- reactive({
    req(input$series,input$price_dates)
    subset_dates(series_frame(data(), input$series), input$price_dates)
  })
  observeEvent(input$price_latest_year,{
    d <- series_frame(data(),input$series); last <- max(d$week_start)
    updateDateRangeInput(session,"price_dates",start=max(min(d$week_start),last-365),end=last)
  })
  output$explorer_summary <- renderUI({
    d <- active_series()
    valid <- d[is.finite(d$value),]
    if (!nrow(valid)) return(note("No observed prices in this range."))
    last <- tail(valid,1); first <- head(valid,1)
    note(paste(last$label,":",nrow(valid),"observations · latest",eur(last$value),last$unit,
               "· change",signed_pct(100*(last$value/first$value-1)),
               "from first available observation in selected range."))
  })
  output$explorer_plot <- renderPlotly({
    d <- active_series()
    validate(need(nrow(d)>0,"No observations in this date range."))
    series_plot(d,d$label[1],d$unit[1])
  })
  selected_horizon <- reactive({ req(input$horizon); as.numeric(input$horizon) })
  selected_forecast <- reactive({
    f <- data()$forecast
    f[f$weeks_ahead == selected_horizon(),,drop=FALSE]
  })
  diag_ready <- reactive(!is.null(data()$diagnostics))
  selected_accuracy <- reactive({
    req(diag_ready(),input$period)
    a <- data()$diagnostics$accuracy
    a[a$period==input$period & a$weeks_ahead==selected_horizon(),,drop=FALSE]
  })
  selected_intervals <- reactive({
    req(diag_ready(),input$period)
    i <- data()$diagnostics$intervals
    i[i$period==input$period & i$weeks_ahead==selected_horizon(),,drop=FALSE]
  })
  output$forecast_details <- renderUI({
    req(input$period)
    f <- selected_forecast()
    recent <- if (input$period=="last_156_weeks") f[["inside_3y_%"]] else f[["inside_last_year_%"]]
    div(class="market-grid three",
        metric(paste(f$weeks_ahead,"week forecast"),eur(f$forecast),"EUR / 100 kg",
               paste("Target",week_label(f$week_start))),
        metric("Published range",paste0(eur(f$low)," – ",eur(f$high)),"EUR / 100 kg",
               "Expanding historical 80% error range"),
        metric("Observed coverage",pct(recent),unname(dashboard_periods[[input$period]]),
               if(recent<80) "Below nominal 80% target" else "At or above nominal 80% target",
               if(recent<80) "caution" else "positive"))
  })
  output$forecast_plot <- renderPlotly({
    f <- data()$forecast; chosen <- selected_horizon()
    f$color <- ifelse(f$weeks_ahead==chosen,green,"#97B4A7")
    f$hover <- paste0(f$weeks_ahead," weeks<br>",week_label(f$week_start),
      "<br>Point €",sprintf("%.2f",f$forecast),"<br>Range €",sprintf("%.2f",f$low),
      "–€",sprintf("%.2f",f$high),"<br>Recent coverage ",sprintf("%.1f%%",f[["inside_last_year_%"]]))
    p <- plot_ly(x=f$weeks_ahead,y=f$forecast,type="scatter",mode="markers",
      marker=list(color=f$color,size=11),text=f$hover,hoverinfo="text",name="Point estimate",
      error_y=list(type="data",symmetric=FALSE,array=f$high-f$forecast,
                   arrayminus=f$forecast-f$low,visible=TRUE,color="#75A591",thickness=2,width=7))
    p <- plot_style(p,"Weeks ahead","EUR/100 kg",FALSE)
    plotly::layout(p,xaxis=list(tickvals=dashboard_horizons,range=c(0,13),title="Weeks ahead"))
  })
  output$diagnostic_status <- renderUI({
    if (diag_ready()) note(paste("Week 2 diagnostics:",data()$diagnostic_message),"positive")
    else note(data()$diagnostic_message,"caution")
  })
  output$accuracy_plot <- renderPlotly({
    validate(need(diag_ready(),data()$diagnostic_message))
    a <- selected_accuracy()
    a <- a[order(a$mae_eur_100kg,decreasing=TRUE),]
    a$label <- unname(dashboard_models[a$model])
    a$color <- ifelse(a$model=="production",green,"#B9C9C0")
    p <- plot_ly(x=a$mae_eur_100kg,y=factor(a$label,levels=a$label),type="bar",orientation="h",
                 marker=list(color=a$color),hovertemplate="%{y}<br>MAE €%{x:.2f}<extra></extra>")
    p <- plot_style(p,"MAE (EUR/100 kg)",NULL,FALSE)
    plotly::layout(p,margin=list(l=150,r=18,b=55,t=15),yaxis=list(automargin=TRUE))
  })
  output$coverage_plot <- renderPlotly({
    validate(need(diag_ready(),data()$diagnostic_message))
    req(input$period)
    i <- data()$diagnostics$intervals
    i <- i[i$period==input$period & i$calibration %in% c("expanding_80","expanding_90"),]
    p <- plot_ly()
    for (name in c("expanding_80","expanding_90")) {
      v <- i[i$calibration==name,]; col <- if (name=="expanding_80") green else gold
      p <- add_lines(p,x=v$weeks_ahead,y=v$coverage_pct,name=dashboard_calibrations[[name]],
        line=list(color=col,width=2.5),inherit=FALSE,hovertemplate="%{x} weeks<br>%{y:.1f}%<extra></extra>")
      p <- add_markers(p,x=v$weeks_ahead,y=v$coverage_pct,marker=list(color=col,size=7),
        name=dashboard_calibrations[[name]],showlegend=FALSE,inherit=FALSE,hovertemplate="%{y:.1f}%<extra></extra>")
      p <- add_lines(p,x=c(1,12),y=rep(v$target_pct[1],2),line=list(color=col,dash="dash"),
                     inherit=FALSE,showlegend=FALSE,hoverinfo="skip")
    }
    p <- plot_style(p,"Weeks ahead","Observed coverage (%)")
    plotly::layout(p,xaxis=list(tickvals=dashboard_horizons,title="Weeks ahead"),yaxis=list(range=c(0,105),title="Coverage (%)"))
  })
  output$accuracy_table <- renderUI({
    if (!diag_ready()) return(note("No validated diagnostics in this snapshot.","caution"))
    a <- selected_accuracy()
    simple_table(data.frame(Model=unname(dashboard_models[a$model]),
      MAE=sprintf("%.2f",a$mae_eur_100kg),RMSE=sprintf("%.2f",a$rmse_eur_100kg),
      Bias=sprintf("%+.2f",a$bias_eur_100kg),Skill=ifelse(is.na(a$mae_skill_pct),"Unavailable",sprintf("%+.1f%%",a$mae_skill_pct)),
      check.names=FALSE))
  })
  output$interval_table <- renderUI({
    if (!diag_ready()) return(note("No validated diagnostics in this snapshot.","caution"))
    i <- selected_intervals()
    simple_table(data.frame(Range=unname(dashboard_calibrations[i$calibration]),
      Coverage=sprintf("%.1f%%",i$coverage_pct),Below=sprintf("%.1f%%",i$below_pct),
      Above=sprintf("%.1f%%",i$above_pct),`Width (EUR)`=sprintf("%.2f",i$mean_width_eur_100kg),
      Score=sprintf("%.2f",i$mean_interval_score),check.names=FALSE))
  })
  observeEvent(input$adverse,{updateSliderInput(session,"pig_shock",value=-10);updateSliderInput(session,"grain_shock",value=10)})
  observeEvent(input$favorable,{updateSliderInput(session,"pig_shock",value=10);updateSliderInput(session,"grain_shock",value=-10)})
  observeEvent(input$reset_risk,{updateSliderInput(session,"pig_shock",value=0);updateSliderInput(session,"grain_shock",value=0)})
  scenario <- reactive({
    req(input$pig_shock,input$grain_shock)
    validate(need(!is.null(data()$reference),"No complete pig/feed reference."))
    simulate_market_shock(data()$reference,input$pig_shock,input$grain_shock)
  })
  output$risk_reference <- renderUI({
    r <- data()$reference
    if (is.null(r)) return(note("No complete pig and grain reference week.","caution"))
    note(paste("Reference week",week_label(r$week),"· Pig",eur(r$pig),"/100 kg · Grain",
               eur(r$grain),"/tonne · Observed ratio",fmt(r$ratio),"kg/kg"))
  })
  output$risk_result <- renderUI({
    s <- scenario()
    div(class="risk-result",div(class="risk-primary",div(class="metric-label","Simulated purchasing power"),
       div(id="risk_ratio",class="risk-value",paste(fmt(s$signal_kg_grain_per_kg_pig),"kg/kg")),
       div(id="risk_change",class=if(s$change_vs_observed_pct<0) "risk-negative" else "risk-positive",
           paste(signed_pct(s$change_vs_observed_pct),"vs observed"))),
       div(class="risk-assumptions",span(paste("Pig:",eur(s$pig_eur_100kg),"/100 kg")),
           span(paste("Grain:",eur(s$grain_eur_t),"/tonne"))))
  })
  output$risk_plot <- renderPlotly({
    r <- data()$reference;s <- scenario()
    v <- c(r$ratio,s$signal_kg_grain_per_kg_pig,r$median)
    p <- plot_ly(x=c("Observed","Scenario","Historical median"),y=v,type="bar",
      marker=list(color=c("#9AB9A9",if(v[2]<v[1]) gold else green,"#B9C5BC")),
      hovertemplate="%{x}<br>%{y:.2f} kg/kg<extra></extra>")
    plot_style(p,NULL,"kg grain / kg pig",FALSE)
  })
  output$preset_table <- renderUI({
    if (!diag_ready()) return(note("Verified Python preset scenarios are unavailable. The interactive calculation still uses the loaded complete observation.","caution"))
    s <- data()$diagnostics$scenarios
    simple_table(data.frame(Scenario=s$scenario,Pig=sprintf("%+.0f%%",s$pig_change_pct),
      Grain=sprintf("%+.0f%%",s$grain_change_pct),`Grain/pig kg`=sprintf("%.2f",s$signal_kg_grain_per_kg_pig),
      Change=sprintf("%+.1f%%",s$change_vs_observed_pct),check.names=FALSE))
  })
  # Re-evaluate the freshness of the weather data even in a long-lived session.
  fresh_weather <- reactive({
    invalidateLater(60000,session)
    active_weather(data()$weather)
  })
  selected_weather <- reactive({
    w <- fresh_weather()
    req(!is.null(w$rows),input$weather_location)
    w$rows[w$rows$location==input$weather_location,,drop=FALSE]
  })
  output$weather_status <- renderUI({
    w <- fresh_weather()
    if(is.null(w$rows)) return(note(w$message,"caution"))
    note(paste("Retrieved",format(w$rows$retrieved[1],"%d %b %Y %H:%M UTC",tz="UTC"),
                "· forecasts expire 36 hours after retrieval ·",nrow(w$rows)/3,"remaining days"),"positive")
  })
  output$weather_summary <- renderUI({
    w <- fresh_weather()
    if(is.null(w$rows)) return(NULL)
    d <- selected_weather()
    div(class="market-grid three",
        metric("Lowest minimum",paste0(fmt(min(d$min_c),1),"°C"),"Daily low","Remaining outlook"),
        metric("Highest maximum",paste0(fmt(max(d$max_c),1),"°C"),"Daily high","Remaining outlook"),
        metric("Flagged days",as.character(sum(weather_flags(d)!="None")),"Illustrative planning flags",
               "Not official weather warnings",if(any(weather_flags(d)!="None")) "caution" else "positive"))
  })
  output$weather_temperature <- renderPlotly({
    validate(need(!is.null(fresh_weather()$rows),"No fresh weather values."))
    d <- selected_weather()
    p <- plot_ly(x=d$date,y=d$min_c,type="scatter",mode="lines+markers",name="Daily low",
                 line=list(color="#557D9E",width=2))
    p <- add_lines(p,x=d$date,y=d$max_c,name="Daily high",inherit=FALSE,line=list(color=gold,width=2))
    plot_style(p,"Date","°C")
  })
  output$weather_rain <- renderPlotly({
    validate(need(!is.null(fresh_weather()$rows),"No fresh weather values."))
    d <- selected_weather(); p <- plot_ly(x=d$date,y=d$rain_mm,type="bar",marker=list(color="#557D9E"))
    plot_style(p,"Date","mm",FALSE)
  })
  output$weather_table <- renderUI({
    if(is.null(fresh_weather()$rows)) return(note("No fresh daily forecast is available.","caution"))
    d <- selected_weather()
    simple_table(data.frame(Date=week_label(d$date),`Min (°C)`=sprintf("%.1f",d$min_c),
      `Max (°C)`=sprintf("%.1f",d$max_c),`Precip. (mm)`=sprintf("%.1f",d$rain_mm),
      `Gust (km/h)`=sprintf("%.1f",d$gust_kmh),`Planning flags`=weather_flags(d),check.names=FALSE))
  })
  output$weather_download_ui <- renderUI({
    if(is.null(fresh_weather()$rows)) return(tags$p(class="small-detail","Weather download unavailable until refreshed."))
    downloadButton("download_weather","Download selected weather",class="btn-outline-primary")
  })
  output$quality_table <- renderUI({
    d <- data()
    quality_row <- function(df,col,label,unit) {
      rows <- df[is.finite(df[[col]]),,drop=FALSE]; n <- nrow(rows)
      data.frame(Series=label,Unit=unit,`Latest observed week`=if(n) week_label(max(rows$week_start)) else "Unavailable",
        Observations=n,`Missing rows`=sum(is.na(df[[col]])),check.names=FALSE)
    }
    simple_table(rbind(quality_row(d$pig,"price_eur","Class E","EUR/100 kg"),
      quality_row(d$feed,"Feed wheat","Feed wheat","EUR/t"),quality_row(d$feed,"Feed barley","Feed barley","EUR/t"),
      quality_row(d$signal,"signal","Complete price-grain signal","kg/kg")))
  })
  output$data_diag_status <- renderUI({note(data()$diagnostic_message,if(diag_ready()) "positive" else "caution")})
  observeEvent(input$reload_data,{
    revised <- tryCatch(load_snapshot(),error=function(e)e)
    if(inherits(revised,"error")) {
      reload_message(paste("Reload rejected — previous snapshot retained:",conditionMessage(revised)))
      showNotification("Reload rejected. The previously loaded snapshot is retained.",type="error")
    } else {
      data(revised)
      updateDateRangeInput(session,"price_dates",
        start=max(min(revised$pig$week_start),max(revised$pig$week_start)-365*3),
        end=max(revised$pig$week_start),min=min(revised$pig$week_start),max=max(revised$pig$week_start))
      reload_message(paste("Reloaded local snapshot; latest Class E week",week_label(max(revised$pig$week_start))))
    }
  })
  output$reload_status <- renderUI(tags$p(class="small-detail",reload_message()))
  csv_download <- function(name,make_data) {
    downloadHandler(filename=function() name,content=function(file)
      utils::write.csv(make_data(),file,row.names=FALSE,na=""))
  }
  output$download_weather <- csv_download("regional_weather.csv",function() {
    d <- selected_weather(); d[,weather_columns,drop=FALSE]
  })
  output$download_prices <- csv_download("filtered_prices.csv",active_series)
  output$download_forecast <- csv_download("forecast.csv",function()data()$forecast)
  output$download_signal <- csv_download("signal.csv",function()data()$signal)
  output$download_scenario <- csv_download("market_scenario.csv",scenario)
  output$download_accuracy <- csv_download("forecast_accuracy.csv",function(){req(diag_ready());data()$diagnostics$accuracy})
  output$download_intervals <- csv_download("forecast_interval_diagnostics.csv",function(){req(diag_ready());data()$diagnostics$intervals})
  output$download_presets <- csv_download("market_risk_scenarios.csv",function(){req(diag_ready());data()$diagnostics$scenarios})
  output$diagnostic_downloads <- renderUI({
    if (!diag_ready()) return(note("Week 2 diagnostic CSVs are not available."))
    div(class="download-list",downloadButton("download_accuracy","Model accuracy CSV",class="btn-outline-primary"),
        downloadButton("download_intervals","Interval diagnostics CSV",class="btn-outline-primary"),
        downloadButton("download_presets","Stress scenarios CSV",class="btn-outline-primary"))
  })
  report_download <- function(name) downloadHandler(filename=function()name,content=function(file){
    req(!is.null(data()$reports[[name]]));writeLines(data()$reports[[name]],file,useBytes=TRUE)
  })
  output$download_summary <- report_download("weekly_summary.md")
  output$download_reliability <- report_download("forecast_reliability.md")
  output$report_downloads <- renderUI({
    r <- data()$reports
    div(class="download-list",
      if (!is.null(r[["weekly_summary.md"]])) downloadButton("download_summary","Weekly market summary",class="btn-outline-primary"),
      if (!is.null(r[["forecast_reliability.md"]])) downloadButton("download_reliability","Reliability report",class="btn-outline-primary"))
  })
}

shinyApp(ui,server)
