# Independently verify Week 6 descriptive statistics in base R.
# Usage: Rscript R/check_eu_markets.R [output directory]
# Shiny automatically sources R/*.R. Run the verifier only as a CLI.
check_eu_markets <- function(args = commandArgs(trailingOnly = TRUE)) {
  if (length(args) > 1) stop("Usage: Rscript R/check_eu_markets.R [output directory]")
  root <- if (length(args)) args[1] else "data/clean"
  codes <- c("BE","BG","CZ","DK","DE","EE","IE","EL","ES","FR","HR","IT","CY",
             "LV","LT","LU","HU","MT","NL","AT","PL","PT","RO","SI","SK","FI","SE","EU")
  read_table <- function(name) read.csv(file.path(root, name), na.strings = c("", "NA"),
                                        check.names = FALSE, stringsAsFactors = FALSE)
  panel <- read_table("eu_class_e_prices.csv")
  stopifnot(identical(names(panel), c("week_start", codes)))
  days <- as.Date(panel$week_start, format = "%Y-%m-%d")
  stopifnot(length(days) >= 2, !anyNA(days), all(diff(days) == 7),
            all(format(days, "%u") == "1"))
  prices <- as.matrix(panel[codes])
  stopifnot(is.numeric(prices), all(is.na(prices) | (is.finite(prices) & prices > 0)))
  matched <- which(!is.na(prices[, "BE"]) & !is.na(prices[, "EU"]))
  stopifnot(length(matched) > 0)
  last <- max(matched)
  prices <- prices[seq_len(last), , drop = FALSE]
  days <- days[seq_len(last)]
  ref <- as.character(days[last])
  s <- read_table("eu_market_statistics.csv")
  corr <- read_table("eu_market_correlations.csv")
  spread <- read_table("eu_belgium_spread.csv")
  stopifnot(identical(s$market_code, codes), identical(corr$market_code, codes[codes != "BE"]),
            all(s$reference_week == ref), all(corr$reference_week == ref),
            identical(spread$week_start, as.character(days)))
  # The Python CSVs round to eight decimals. Check values, missingness and row identity.
  checks <- 0L
  check_numeric <- function(actual, expected, label) {
    if (length(actual) != length(expected) || any(is.na(actual) != is.na(expected)))
      stop(paste(label, "missingness/length mismatch"))
    keep <- !is.na(expected)
    if (any(!is.finite(actual[keep])) || any(abs(actual[keep] - expected[keep]) > 1e-7))
      stop(paste(label, "numeric mismatch"))
    checks <<- checks + 1L
  }
  current <- prices[last, ]
  lagchange <- function(k) {
    if (last <= k) return(rep(NA_real_, length(codes)))
    100 * (current / prices[last-k, ] - 1)
  }
  logs <- rbind(rep(NA_real_, length(codes)), 100 * diff(log(prices)))
  colnames(logs) <- codes
  recent <- tail(logs, 52)
  nrecent <- colSums(!is.na(recent))
  sd52 <- vapply(seq_along(codes), function(j)
    if (nrecent[j] >= 39) sd(recent[, j], na.rm = TRUE) else NA_real_, numeric(1))
  counts <- colSums(!is.na(prices))
  last_dates <- vapply(seq_along(codes), function(j) {
    ix <- which(!is.na(prices[, j]))
    if (length(ix)) as.character(days[max(ix)]) else NA_character_
  }, character(1))
  stopifnot(identical(s$last_observed_week, unname(last_dates)))
  check_numeric(s$price_eur_100kg, current, "price")
  check_numeric(s$reported_weeks, counts, "coverage count")
  check_numeric(s$calendar_weeks, rep(last, length(codes)), "calendar count")
  check_numeric(s$coverage_fraction, counts/last, "coverage fraction")
  check_numeric(s$change_4w_pct, lagchange(4), "4-week change")
  check_numeric(s$change_52w_pct, lagchange(52), "52-week change")
  check_numeric(s$weekly_log_change_sd_52w_pct, sd52, "weekly variation")
  check_numeric(s$weekly_log_change_n_52w, nrecent, "weekly variation count")
  check_numeric(s$spread_to_eu_eur_100kg, current - current["EU"], "absolute spread")
  check_numeric(s$spread_to_eu_pct, 100*(current/current["EU"]-1), "relative spread")
  p <- codes[codes != "BE"]
  n <- vapply(p, function(code) sum(complete.cases(logs[, c("BE",code)])), integer(1))
  r <- vapply(p, function(code) {
    x <- logs[, c("BE", code)]
    x <- x[complete.cases(x), , drop = FALSE]
    if (nrow(x) < 26 || sd(x[,1]) == 0 || sd(x[,2]) == 0) return(NA_real_)
    cor(x[,1], x[,2])
  }, numeric(1))
  check_numeric(corr$matched_weekly_log_changes, n, "correlation count")
  check_numeric(corr$pearson_log_change_correlation, r, "correlation")
  check_numeric(spread$be_eur_100kg, prices[, "BE"], "Belgian series")
  check_numeric(spread$eu_eur_100kg, prices[, "EU"], "EU series")
  check_numeric(spread$be_minus_eu_eur_100kg, prices[, "BE"]-prices[, "EU"], "spread series")
  check_numeric(spread$be_minus_eu_pct, 100*(prices[, "BE"]/prices[, "EU"]-1), "relative spread series")
  write.csv(data.frame(reference_week=ref, checks=checks, countries=27L,
                       report_rows=nrow(panel), result="PASS"),
            file.path(root, "eu_r_validation.csv"), row.names=FALSE)
  cat("Independent R validation passed:", checks, "numeric comparisons;", ref, "\n")
}

if (sys.nframe() == 0L) check_eu_markets()
