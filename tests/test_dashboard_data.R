source(file.path("R", "dashboard_data.R"))

expect_error <- function(expression, pattern) {
  error <- tryCatch(
    {
      force(expression)
      NULL
    },
    error = function(error) error
  )
  if (is.null(error) || !grepl(pattern, conditionMessage(error), fixed = TRUE)) {
    stop("Expected an error containing: ", pattern)
  }
}

write_fixture <- function(path, header, rows) {
  utils::write.table(
    rows,
    file = path,
    sep = ",",
    row.names = FALSE,
    col.names = header,
    quote = TRUE,
    na = ""
  )
}

make_project <- function() {
  root <- tempfile("shiny-dashboard-")
  clean <- file.path(root, "data", "clean")
  dir.create(clean, recursive = TRUE)
  write_fixture(
    file.path(clean, "pig_prices.csv"),
    c("week_start", "pigClass", "price_eur"),
    data.frame(
      date = c("2026-01-05", "2026-01-05", "2026-01-12"),
      class = c("E", "S", "E"),
      price = c(135.2, 140.1, 136.0)
    )
  )
  write_fixture(
    file.path(clean, "feed_prices.csv"),
    c("week_start", "Feed barley", "Feed wheat"),
    data.frame(date = "2026-01-05", barley = 190.5, wheat = 198.2)
  )
  write_fixture(
    file.path(clean, "signal.csv"),
    c("week_start", "pig_eur_100kg", "grain_eur_t", "signal"),
    data.frame(date = "2026-01-05", pig = 135.2, grain = 194.35, signal = 6.96)
  )
  write_fixture(
    file.path(clean, "forecast.csv"),
    c(
      "week_start", "weeks_ahead", "forecast", "low", "high",
      "inside_3y_%", "inside_last_year_%"
    ),
    data.frame(
      date = "2026-02-02", horizon = 4, point = 137, low = 124, high = 150,
      coverage_3y = 82, coverage_last_year = 65
    )
  )
  root
}

test_required_data_and_class_filter <- function() {
  root <- make_project()
  on.exit(unlink(root, recursive = TRUE))
  data <- load_dashboard_data(root)
  stopifnot(nrow(data$pig) == 2)
  stopifnot(all(data$pig$pigClass == "E"))
  stopifnot(inherits(data$pig$week_start, "Date"))
  stopifnot(is.numeric(data$feed[["Feed wheat"]]))
  stopifnot(identical(data$weather_available, FALSE))
  stopifnot(nrow(data$weather) == 0)
  stopifnot(grepl("07_weather.py", data$weather_message, fixed = TRUE))
}

test_optional_weather_is_loaded_when_present <- function() {
  root <- make_project()
  on.exit(unlink(root, recursive = TRUE))
  path <- file.path(root, "data", "clean", "weather_outlook.csv")
  write_fixture(
    path,
    dashboard_columns$weather,
    data.frame(
      date = "2026-01-05",
      minimum = 1.5,
      maximum = 7.5,
      precipitation = 0,
      wind = 20,
      alerts = "No configured thresholds reached",
      status = "Complete",
      fetched = "2026-01-05T12:00:00Z",
      location = "Ghent, Belgium",
      latitude = 51.05,
      longitude = 3.72
    )
  )
  data <- load_dashboard_data(root)
  stopifnot(identical(data$weather_available, TRUE))
  stopifnot(nrow(data$weather) == 1)
  stopifnot(inherits(data$weather$date, "Date"))
  stopifnot(data$weather$maximum_temperature_c[[1]] == 7.5)
}

test_missing_required_output_is_not_silently_ignored <- function() {
  root <- make_project()
  on.exit(unlink(root, recursive = TRUE))
  unlink(file.path(root, "data", "clean", "forecast.csv"))
  expect_error(load_dashboard_data(root), "Missing forecast output")
}

test_invalid_numeric_data_is_reported <- function() {
  root <- make_project()
  on.exit(unlink(root, recursive = TRUE))
  path <- file.path(root, "data", "clean", "feed_prices.csv")
  write_fixture(
    path,
    dashboard_columns$feed,
    data.frame(date = "2026-01-05", barley = "not-a-price", wheat = 198.2)
  )
  expect_error(load_dashboard_data(root), "non-numeric value in Feed barley")
}

test_missing_signal_values_remain_missing <- function() {
  root <- make_project()
  on.exit(unlink(root, recursive = TRUE))
  path <- file.path(root, "data", "clean", "signal.csv")
  write_fixture(
    path,
    dashboard_columns$signal,
    data.frame(date = "2026-01-05", pig = 135.2, grain = NA, signal = NA)
  )
  data <- load_dashboard_data(root)
  stopifnot(is.na(data$signal$grain_eur_t[[1]]))
  stopifnot(is.na(data$signal$signal[[1]]))
}

test_required_data_and_class_filter()
test_optional_weather_is_loaded_when_present()
test_missing_required_output_is_not_silently_ignored()
test_invalid_numeric_data_is_reported()
test_missing_signal_values_remain_missing()
message("All dashboard data tests passed.")
