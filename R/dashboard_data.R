dashboard_columns <- list(
  pig = c("week_start", "pigClass", "price_eur"),
  feed = c("week_start", "Feed barley", "Feed wheat"),
  signal = c("week_start", "pig_eur_100kg", "grain_eur_t", "signal"),
  forecast = c(
    "week_start", "weeks_ahead", "forecast", "low", "high",
    "inside_3y_%", "inside_last_year_%"
  ),
  weather = c(
    "date", "minimum_temperature_c", "maximum_temperature_c",
    "precipitation_mm", "maximum_wind_kmh", "alerts", "data_status",
    "fetched_at_utc", "reference_location", "latitude", "longitude"
  )
)

read_dashboard_csv <- function(path, required_columns, label) {
  if (!file.exists(path)) {
    stop(
      sprintf(
        "Missing %s: %s. Run the project data pipeline before starting the app.",
        label,
        path
      ),
      call. = FALSE
    )
  }

  data <- utils::read.csv(
    path,
    check.names = FALSE,
    stringsAsFactors = FALSE,
    na.strings = c("", "NA")
  )
  missing_columns <- setdiff(required_columns, names(data))
  if (length(missing_columns) > 0) {
    stop(
      sprintf(
        "%s is missing required columns: %s.",
        label,
        paste(missing_columns, collapse = ", ")
      ),
      call. = FALSE
    )
  }
  data
}

parse_dashboard_dates <- function(data, column, label) {
  values <- as.character(data[[column]])
  parsed <- as.Date(values, format = "%Y-%m-%d")
  if (anyNA(parsed)) {
    stop(
      sprintf("%s contains a missing or invalid %s date.", label, column),
      call. = FALSE
    )
  }
  data[[column]] <- parsed
  data
}

parse_dashboard_numbers <- function(data, columns, label, required = character()) {
  for (column in columns) {
    raw <- as.character(data[[column]])
    missing <- is.na(raw) | !nzchar(trimws(raw))
    parsed <- suppressWarnings(as.numeric(raw))
    invalid <- !missing & (is.na(parsed) | !is.finite(parsed))
    if (any(invalid)) {
      stop(
        sprintf("%s contains a non-numeric value in %s.", label, column),
        call. = FALSE
      )
    }
    if (column %in% required && any(missing)) {
      stop(
        sprintf("%s contains a missing value in %s.", label, column),
        call. = FALSE
      )
    }
    parsed[missing] <- NA_real_
    data[[column]] <- parsed
  }
  data
}

empty_weather_table <- function() {
  data.frame(
    date = as.Date(character()),
    minimum_temperature_c = numeric(),
    maximum_temperature_c = numeric(),
    precipitation_mm = numeric(),
    maximum_wind_kmh = numeric(),
    alerts = character(),
    data_status = character(),
    fetched_at_utc = character(),
    reference_location = character(),
    latitude = numeric(),
    longitude = numeric(),
    stringsAsFactors = FALSE,
    check.names = FALSE
  )
}

load_dashboard_data <- function(project_root = ".") {
  clean_dir <- file.path(project_root, "data", "clean")

  pig <- read_dashboard_csv(
    file.path(clean_dir, "pig_prices.csv"),
    dashboard_columns$pig,
    "pig-price output"
  )
  pig <- parse_dashboard_dates(pig, "week_start", "pig-price output")
  pig <- parse_dashboard_numbers(pig, "price_eur", "pig-price output")
  pig <- pig[pig$pigClass == "E", , drop = FALSE]
  if (nrow(pig) == 0) {
    stop("Pig-price output contains no Class E observations.", call. = FALSE)
  }
  pig <- pig[order(pig$week_start), , drop = FALSE]

  feed <- read_dashboard_csv(
    file.path(clean_dir, "feed_prices.csv"),
    dashboard_columns$feed,
    "feed-price output"
  )
  feed <- parse_dashboard_dates(feed, "week_start", "feed-price output")
  feed <- parse_dashboard_numbers(
    feed,
    c("Feed barley", "Feed wheat"),
    "feed-price output"
  )
  feed <- feed[order(feed$week_start), , drop = FALSE]

  signal <- read_dashboard_csv(
    file.path(clean_dir, "signal.csv"),
    dashboard_columns$signal,
    "price-grain signal output"
  )
  signal <- parse_dashboard_dates(signal, "week_start", "price-grain signal output")
  signal <- parse_dashboard_numbers(
    signal,
    c("pig_eur_100kg", "grain_eur_t", "signal"),
    "price-grain signal output"
  )
  signal <- signal[order(signal$week_start), , drop = FALSE]

  forecast <- read_dashboard_csv(
    file.path(clean_dir, "forecast.csv"),
    dashboard_columns$forecast,
    "forecast output"
  )
  forecast <- parse_dashboard_dates(forecast, "week_start", "forecast output")
  forecast <- parse_dashboard_numbers(
    forecast,
    c(
      "weeks_ahead", "forecast", "low", "high",
      "inside_3y_%", "inside_last_year_%"
    ),
    "forecast output",
    required = "weeks_ahead"
  )
  forecast <- forecast[order(forecast$weeks_ahead), , drop = FALSE]
  if (nrow(forecast) == 0) {
    stop("Forecast output contains no forecast rows.", call. = FALSE)
  }

  weather_path <- file.path(clean_dir, "weather_outlook.csv")
  weather_available <- file.exists(weather_path)
  weather_message <- NULL
  if (weather_available) {
    weather <- read_dashboard_csv(
      weather_path,
      dashboard_columns$weather,
      "weather outlook"
    )
    weather <- parse_dashboard_dates(weather, "date", "weather outlook")
    weather <- parse_dashboard_numbers(
      weather,
      c(
        "minimum_temperature_c", "maximum_temperature_c",
        "precipitation_mm", "maximum_wind_kmh", "latitude", "longitude"
      ),
      "weather outlook"
    )
    required_weather_text <- c(
      "alerts", "data_status", "fetched_at_utc", "reference_location"
    )
    for (column in required_weather_text) {
      if (anyNA(weather[[column]]) || any(!nzchar(trimws(weather[[column]])))) {
        stop(
          sprintf("Weather outlook contains a missing value in %s.", column),
          call. = FALSE
        )
      }
    }
    weather <- weather[order(weather$date), , drop = FALSE]
    weather_available <- nrow(weather) > 0
    if (!weather_available) {
      weather_message <- paste(
        "The weather file exists but has no forecast rows.",
        "Run python 07_weather.py to create a fresh outlook."
      )
    }
  } else {
    weather <- empty_weather_table()
    weather_message <- paste(
      "No weather outlook file is available.",
      "Run python 07_weather.py from the project root to fetch one."
    )
  }

  list(
    pig = pig,
    feed = feed,
    signal = signal,
    forecast = forecast,
    weather = weather,
    weather_available = weather_available,
    weather_message = weather_message
  )
}
