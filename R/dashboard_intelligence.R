# Pure data, validation and scenario helpers for the Shiny application.
# The dashboard never downloads data or fits a model during a UI interaction.
dashboard_horizons <- c(1, 4, 8, 12)
dashboard_models <- c(last_value = "Last price", seasonal_naive = "Same week last year",
                      drift = "Random walk + drift", ar1_difference = "AR(1) price changes",
                      direct_regression = "Direct regression", production = "Published rule")
dashboard_periods <- c("last_52_weeks" = "Latest 52 weeks",
                       "last_156_weeks" = "Latest 156 weeks")
dashboard_calibrations <- c(expanding_80 = "Published 80%", trailing_52w_80 = "Trailing 52w 80%",
                            trailing_156w_80 = "Trailing 156w 80%", expanding_90 = "Exploratory 90%")

last_available <- function(data, column, date_column = "week_start") {
  data <- data[is.finite(data[[column]]), , drop = FALSE]
  if (!nrow(data)) return(NULL)
  data[which.max(data[[date_column]]), , drop = FALSE]
}

require_condition <- function(ok, message) {
  if (length(ok) != 1L || is.na(ok) || !ok) stop(message, call. = FALSE)
}

valid_prices <- function(values, allow_missing = FALSE) {
  all((is.finite(values) & values > 0) | (allow_missing & is.na(values)))
}

validate_market_snapshot <- function(data) {
  for (name in c("pig", "feed", "signal")) {
    require_condition(nrow(data[[name]]) > 0 && !anyDuplicated(data[[name]]$week_start),
                      paste(name, "contains duplicate or no observations"))
  }
  require_condition(valid_prices(data$pig$price_eur), "Invalid Class E prices")
  for (col in c("Feed barley", "Feed wheat")) {
    require_condition(valid_prices(data$feed[[col]], TRUE), paste("Invalid", col, "prices"))
  }
  require_condition(valid_prices(data$signal$pig_eur_100kg) &&
                      valid_prices(data$signal$grain_eur_t, TRUE) &&
                      valid_prices(data$signal$signal, TRUE), "Invalid signal data")
  p <- match(data$signal$week_start, data$pig$week_start)
  f <- match(data$signal$week_start, data$feed$week_start)
  require_condition(!anyNA(p) && max(data$signal$week_start) == max(data$pig$week_start) &&
                      all(abs(data$signal$pig_eur_100kg - data$pig$price_eur[p]) < 1e-8),
                    "Pig and signal files describe different snapshots")
  grain <- (data$feed[["Feed wheat"]][f] + data$feed[["Feed barley"]][f]) / 2
  expected <- 10 * data$signal$pig_eur_100kg / grain
  agree <- function(a, b) {
    identical(is.na(a), is.na(b)) && all(abs(a[!is.na(a)] - b[!is.na(b)]) < 1e-8)
  }
  require_condition(agree(data$signal$grain_eur_t, grain) && agree(data$signal$signal, expected),
                    "Feed and signal files describe different snapshots")
  fc <- data$forecast
  require_condition(identical(as.numeric(fc$weeks_ahead), dashboard_horizons) &&
                      all(fc$week_start == max(data$pig$week_start) + 7 * fc$weeks_ahead),
                    "Forecast targets do not match the latest Class E price")
  require_condition(all(is.finite(fc$forecast) & is.finite(fc$low) & is.finite(fc$high) &
                          fc$low <= fc$forecast & fc$forecast <= fc$high),
                    "Invalid published forecast bounds")
  for (col in c("inside_3y_%", "inside_last_year_%")) {
    require_condition(all(is.finite(fc[[col]]) & fc[[col]] >= 0 & fc[[col]] <= 100),
                      "Invalid forecast coverage")
  }
  invisible(data)
}

scenario_reference <- function(data) {
  row <- last_available(data$signal, "signal")
  if (is.null(row)) return(NULL)
  list(week = row$week_start[[1]], pig = row$pig_eur_100kg[[1]],
       grain = row$grain_eur_t[[1]], ratio = row$signal[[1]],
       median = stats::median(data$signal$signal, na.rm = TRUE))
}

simulate_market_shock <- function(reference, pig_change, grain_change) {
  if (is.null(reference)) stop("No complete pig/feed reference week", call. = FALSE)
  for (value in list(pig_change, grain_change)) {
    require_condition(is.numeric(value) && length(value) == 1 && is.finite(value) &&
                        value >= -30 && value <= 30, "Shock must be between -30% and +30%")
  }
  pig <- reference$pig * (1 + pig_change / 100)
  grain <- reference$grain * (1 + grain_change / 100)
  ratio <- 10 * pig / grain
  base <- 10 * reference$pig / reference$grain
  data.frame(reference_week = as.character(reference$week), pig_change_pct = pig_change,
             grain_change_pct = grain_change, pig_eur_100kg = pig, grain_eur_t = grain,
             signal_kg_grain_per_kg_pig = ratio, change_vs_observed_pct = 100 * (ratio / base - 1),
             historical_median_signal = reference$median)
}

read_diagnostic_csvs <- function(root, data) {
  clean <- file.path(root, "data", "clean")
  names_a <- c("weeks_ahead","period","model","n","first_target","last_target",
               "mae_eur_100kg","rmse_eur_100kg","bias_eur_100kg","mae_skill_pct")
  names_i <- c("weeks_ahead","period","calibration","n","target_pct","coverage_pct",
               "below_pct","above_pct","mean_width_eur_100kg","mean_interval_score")
  names_s <- c("reference_week","scenario","pig_change_pct","grain_change_pct","pig_eur_100kg",
               "grain_eur_t","signal_kg_grain_per_kg_pig","change_vs_observed_pct","historical_median_signal")
  a <- read_dashboard_csv(file.path(clean, "forecast_accuracy.csv"), names_a, "Week 2 accuracy")
  i <- read_dashboard_csv(file.path(clean, "forecast_interval_diagnostics.csv"), names_i, "Week 2 ranges")
  s <- read_dashboard_csv(file.path(clean, "market_risk_scenarios.csv"), names_s, "Week 2 scenarios")
  a <- parse_dashboard_dates(parse_dashboard_dates(a, "first_target", "Accuracy"), "last_target", "Accuracy")
  s <- parse_dashboard_dates(s, "reference_week", "Scenarios")
  an <- c("weeks_ahead", "n", "mae_eur_100kg", "rmse_eur_100kg", "bias_eur_100kg", "mae_skill_pct")
  inn <- setdiff(names_i, c("period", "calibration"))
  sn <- setdiff(names_s, c("reference_week", "scenario"))
  a <- parse_dashboard_numbers(a, an, "Accuracy", required = setdiff(an, "mae_skill_pct"))
  i <- parse_dashboard_numbers(i, inn, "Ranges", required = inn)
  s <- parse_dashboard_numbers(s, sn, "Scenarios", required = sn)
  # Validate the full unique key grid, not just row counts.
  key <- function(h,p,m) paste(h,p,m,sep="|")
  expected_a <- expand.grid(h=dashboard_horizons,p=names(dashboard_periods),m=names(dashboard_models))
  expected_i <- expand.grid(h=dashboard_horizons,p=names(dashboard_periods),m=names(dashboard_calibrations))
  actual_a <- key(a$weeks_ahead,a$period,a$model)
  actual_i <- key(i$weeks_ahead,i$period,i$calibration)
  require_condition(!anyDuplicated(actual_a) &&
                      setequal(actual_a,key(expected_a$h,expected_a$p,expected_a$m)),
                    "Accuracy is missing or duplicating model, horizon or period rows")
  require_condition(!anyDuplicated(actual_i) &&
                      setequal(actual_i,key(expected_i$h,expected_i$p,expected_i$m)),
                    "Range diagnostics are missing or duplicating calibration rows")
  sizes <- c(last_52_weeks=52, last_156_weeks=156)
  require_condition(all(a$n == sizes[a$period]) && all(i$n == sizes[i$period]) &&
                      all(a$last_target == max(data$pig$week_start)) &&
                      all(a$first_target == a$last_target - 7*(a$n-1)),
                    "Week 2 diagnostic dates do not match the loaded price snapshot")
  require_condition(all(a$mae_eur_100kg >= 0 & a$rmse_eur_100kg + 1e-8 >= a$mae_eur_100kg),
                    "Invalid accuracy measures")
  levels <- c(expanding_80=80,trailing_52w_80=80,trailing_156w_80=80,expanding_90=90)
  require_condition(all(i$target_pct == levels[i$calibration]) &&
                      all(i$coverage_pct >= 0 & i$coverage_pct <= 100 &
                            i$below_pct >= 0 & i$above_pct >= 0 &
                            abs(i$coverage_pct+i$below_pct+i$above_pct-100) < 1e-6 &
                            i$mean_width_eur_100kg >= 0 & i$mean_interval_score >= 0),
                    "Invalid interval diagnostics")
  # Match published-range coverage to the independently audited diagnostics.
  for (period in names(dashboard_periods)) {
    recent <- i[i$period == period & i$calibration == "expanding_80", ]
    recent <- recent[match(data$forecast$weeks_ahead, recent$weeks_ahead), ]
    col <- if (period == "last_52_weeks") "inside_last_year_%" else "inside_3y_%"
    require_condition(all(abs(recent$coverage_pct - data$forecast[[col]]) <= .011),
                      "Range diagnostics disagree with the published forecast")
  }
  ref <- scenario_reference(data)
  require_condition(!is.null(ref) && nrow(s) == 5 && !anyDuplicated(s$scenario) &&
                      all(s$reference_week == ref$week), "Risk scenarios do not match the latest complete week")
  for (idx in seq_len(nrow(s))) {
    calculated <- simulate_market_shock(ref, s$pig_change_pct[idx], s$grain_change_pct[idx])
    for (col in sn) require_condition(abs(s[[col]][idx]-calculated[[col]][1]) < 1e-6,
                                      paste("Risk scenario does not reconcile:", col))
  }
  list(accuracy=a, intervals=i, scenarios=s)
}

load_market_dashboard <- function(root = ".") {
  data <- load_dashboard_data(root)
  validate_market_snapshot(data)
  data$diagnostics <- tryCatch(read_diagnostic_csvs(root, data), error=function(e) e)
  data$diagnostic_message <- if (inherits(data$diagnostics, "error")) {
    paste("Week 2 diagnostics unavailable:", conditionMessage(data$diagnostics),
          "Run the complete project pipeline and reload.")
  } else {
    paste("Matched to Class E week", format(max(data$pig$week_start), "%Y-%m-%d"))
  }
  if (inherits(data$diagnostics, "error")) data$diagnostics <- NULL
  data$reference <- scenario_reference(data)
  # Report text is captured when the snapshot is loaded rather than served from
  # a file that might be overwritten during the user's session.
  data$reports <- list()
  pig_week <- as.character(max(data$pig$week_start))
  for (name in c("weekly_summary.md", "forecast_reliability.md")) {
    path <- file.path(root, "data", "clean", name)
    if (file.exists(path)) {
      raw <- readLines(path, warn=FALSE, encoding="UTF-8")
      if (any(grepl(pig_week, raw, fixed=TRUE)) &&
          (name != "forecast_reliability.md" || !is.null(data$diagnostics))) data$reports[[name]] <- raw
    }
  }
  data
}

series_frame <- function(data, key) {
  if (identical(key, "pig")) {
    return(data.frame(week_start=data$pig$week_start,value=data$pig$price_eur,
                      label="Class E pig price",unit="EUR/100 kg"))
  }
  require_condition(key %in% c("wheat","barley"), "Unknown price series")
  column <- if (key == "wheat") "Feed wheat" else "Feed barley"
  data.frame(week_start=data$feed$week_start,value=data$feed[[column]],label=column,unit="EUR/tonne")
}

subset_dates <- function(data, dates) {
  require_condition(length(dates)==2 && !anyNA(as.Date(dates)) && dates[1]<=dates[2],
                    "Choose a valid date range")
  data[data$week_start>=as.Date(dates[1]) & data$week_start<=as.Date(dates[2]),,drop=FALSE]
}
