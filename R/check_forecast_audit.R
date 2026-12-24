# Independent base-R reconstruction of the Week 2 audit.
# Usage: Rscript R/check_forecast_audit.R [data/clean]
# No Python calls/packages or previously calculated forecast inputs are used to
# fit this model. CSVs produced by Python are compared only after reconstruction.
# Shiny automatically sources files in R/. Keep the CLI audit inert when
# sourced by the app; execute it only as a standalone Rscript.
check_forecast_audit <- function(args = commandArgs(trailingOnly = TRUE)) {
  root <- if (length(args) == 1) args[[1]] else "data/clean"
  if (length(args) > 1) stop("Usage: Rscript R/check_forecast_audit.R [directory]")
  read_table <- function(name) read.csv(file.path(root, name), check.names = FALSE)
  pigs <- read_table("pig_prices.csv")
  pigs$week_start <- as.Date(pigs$week_start)
  pigs <- pigs[pigs$pigClass == "E" & pigs$week_start >= as.Date("2015-11-16"), ]
  pigs <- pigs[order(pigs$week_start), ]
  dates <- pigs$week_start
  y <- pigs$price_eur
  n <- length(y)
  stopifnot(n >= 336, dates[1] == as.Date("2015-11-16"),
            !anyNA(dates), all(diff(dates) == 7),
            all(is.finite(y) & y > 0), all(pigs$unit == "100 KG"))

  # R uses one-based positions. Python begins at zero-based index 52 for
  # regression training and 168 for the first realized interval error.
  horizons <- c(1L, 4L, 8L, 12L)
  test_weeks <- 156L
  first_error <- 169L
  targets <- seq.int(n - test_weeks + 1L, n)
  stopifnot(min(targets) - max(horizons) >= first_error)
  models <- c("last_value", "seasonal_naive", "drift", "ar1_difference",
              "direct_regression", "production")
  cal_names <- c("expanding_80", "trailing_52w_80", "trailing_156w_80", "expanding_90")
  cal_windows <- c(Inf, 52, 156, Inf)
  cal_levels <- c(.80, .80, .80, .90)

  angle <- 2 * pi * (as.POSIXlt(dates, tz = "UTC")$yday + 1) / 365.25
  year_mean <- as.numeric(stats::filter(y, rep(1/52, 52), sides = 1))
  X <- cbind(1, c(NA_real_, diff(y)), c(rep(NA_real_, 4), diff(y, lag = 4)),
             y - year_mean, sin(angle), cos(angle))

  regression <- function(origin, h) {
    train <- seq.int(53L, origin - h)
    fit <- lm.fit(X[train, , drop = FALSE], y[train + h] - y[train])
    if (fit$rank != ncol(X)) stop("R regression training matrix is rank deficient")
    y[origin] + sum(X[origin, ] * fit$coefficients)
  }
  production <- function(origin, h) if (h == 1L) y[origin] else regression(origin, h)
  candidates <- function(origin, h) {
    known <- y[seq_len(origin)]
    d <- diff(known)
    lag <- head(d, -1L)
    if (max(lag) == min(lag)) {
      coef <- c(mean(tail(d, -1L)), 0)
    } else {
      coef <- lm.fit(cbind(1, lag), tail(d, -1L))$coefficients
    }
    delta <- tail(d, 1)
    ar <- y[origin]
    for (i in seq_len(h)) {
      delta <- coef[1] + coef[2] * delta
      ar <- ar + delta
    }
    reg <- regression(origin, h)
    setNames(c(y[origin], y[origin + h - 52L],
               y[origin] + h * (y[origin] - y[1])/(origin - 1L),
               ar, reg, if (h == 1L) y[origin] else reg), models)
  }
  widths <- function(errors, known_through) {
    known <- errors[first_error:known_through]
    stopifnot(length(known) > 0L, all(is.finite(known)))
    setNames(vapply(seq_along(cal_names), function(i) {
      sample <- if (is.infinite(cal_windows[i])) known else tail(known, cal_windows[i])
      unname(quantile(sample, probs = cal_levels[i], type = 7))
    }, numeric(1L)), paste0("width_", cal_names))
  }

  # First build all independent predictions, calibration widths, and latest
  # production forecasts directly from the raw cleaned Class E observations.
  records <- list()
  latest <- list()
  for (h in horizons) {
    errors <- rep(NA_real_, n)
    for (t in first_error:n) {
      errors[t] <- abs(y[t] - production(t - h, h))
    }
    for (t in targets) {
      origin <- t - h
      record <- as.data.frame(as.list(c(candidates(origin, h),
                                        widths(errors, origin))))
      record$weeks_ahead <- h
      record$origin_week <- as.character(dates[origin])
      record$target_week <- as.character(dates[t])
      record$actual_eur_100kg <- y[t]
      record$known_error_count <- origin - first_error + 1L
      records[[length(records) + 1L]] <- record
    }
    point <- production(n, h)
    width <- widths(errors, n)[["width_expanding_80"]]
    latest[[length(latest) + 1L]] <- data.frame(
      weeks_ahead = h, week_start = as.character(dates[n] + 7L*h),
      forecast = point, low = point - width, high = point + width)
  }
  r_rows <- do.call(rbind, records)
  r_latest <- do.call(rbind, latest)

  # Recompute aggregate error and range measures independently from R's rows.
  r_accuracy <- list()
  r_intervals <- list()
  for (h in horizons) {
    subset_h <- r_rows[r_rows$weeks_ahead == h, ]
    for (k in c(156L, 52L)) {
      sample <- tail(subset_h, k)
      actual <- sample$actual_eur_100kg
      b <- mean(abs(sample$last_value - actual))
      period <- paste0("last_", k, "_weeks")
      for (model in models) {
        e <- sample[[model]] - actual
        r_accuracy[[length(r_accuracy) + 1L]] <- data.frame(
          weeks_ahead = h, period = period, model = model, n = k,
          first_target = sample$target_week[1], last_target = tail(sample$target_week, 1),
          mae_eur_100kg = mean(abs(e)), rmse_eur_100kg = sqrt(mean(e^2)),
          bias_eur_100kg = mean(e), mae_skill_pct = if (b == 0) NA_real_ else 100*(1-mean(abs(e))/b))
      }
      for (i in seq_along(cal_names)) {
        w <- sample[[paste0("width_", cal_names[i])]]
        lo <- sample$production - w
        hi <- sample$production + w
        below <- actual < lo - 1e-9
        above <- actual > hi + 1e-9
        level <- cal_levels[i]
        score <- hi - lo + 2/(1-level)*(pmax(lo-actual, 0) + pmax(actual-hi, 0))
        r_intervals[[length(r_intervals) + 1L]] <- data.frame(
          weeks_ahead = h, period = period, calibration = cal_names[i], n = k,
          target_pct = 100*level, coverage_pct = 100*mean(!(below | above)),
          below_pct = 100*mean(below), above_pct = 100*mean(above),
          mean_width_eur_100kg = mean(2*w), mean_interval_score = mean(score))
      }
    }
  }
  r_accuracy <- do.call(rbind, r_accuracy)
  r_intervals <- do.call(rbind, r_intervals)

  # Key and numerical equality are strict; the released forecast CSV is rounded
  # to cents, so only that file uses a half-cent tolerance.
  checks <- list()
  compare <- function(label, actual, expected, tolerance = 1e-6) {
    if (length(actual) != length(expected)) stop(label, ": row-count mismatch")
    if (is.numeric(expected)) {
      if (!is.numeric(actual) || !identical(is.na(actual), is.na(expected)))
        stop(label, ": nonnumeric field or missing value mismatch")
      present <- !is.na(expected)
      if (!any(present)) {
        max_gap <- 0
      } else {
        gap <- abs(actual[present] - expected[present])
        if (any(!is.finite(gap))) stop(label, ": non-finite difference")
        max_gap <- max(gap)
        if (max_gap > tolerance)
          stop(sprintf("%s: maximum difference %.9g exceeds %.9g", label, max_gap, tolerance))
      }
    } else {
      if (!identical(as.character(actual), as.character(expected)))
        stop(label, ": keys/dates do not match")
      max_gap <- 0
    }
    checks[[length(checks) + 1L]] <<- data.frame(
      check = label, observations = length(expected), max_absolute_difference = max_gap,
      tolerance = tolerance, status = "PASS")
  }
  compare_table <- function(name, expected, tolerance = 1e-6) {
    actual <- read_table(name)
    if (nrow(actual) != nrow(expected)) stop(name, ": row count mismatch")
    for (col in names(expected)) {
      if (!col %in% names(actual)) stop(name, ": missing column ", col)
      compare(paste(name, col, sep = ":"), actual[[col]], expected[[col]], tolerance)
    }
  }
  compare_table("forecast_audit_rows.csv", r_rows)
  compare_table("forecast_accuracy.csv", r_accuracy)
  compare_table("forecast_interval_diagnostics.csv", r_intervals)
  compare_table("forecast.csv", r_latest, 0.0050001)
  out <- do.call(rbind, checks)
  output <- file.path(root, "forecast_r_validation.csv")
  tmp <- tempfile(tmpdir = root)
  write.csv(out, tmp, row.names = FALSE)
  if (!file.rename(tmp, output)) stop("Could not publish R validation CSV")
  cat(sprintf("Independent R forecast audit PASS: %d fields, %d rolling-origin rows.\n",
              nrow(out), nrow(r_rows)))
  invisible(out)
}

if (sys.nframe() == 0L) check_forecast_audit()
