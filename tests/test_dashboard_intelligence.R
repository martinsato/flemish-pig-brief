source("R/check_forecast_audit.R")  # Must be inert when sourced by Shiny.
stopifnot(is.function(check_forecast_audit))
source("R/dashboard_data.R")
source("R/dashboard_intelligence.R")

expect_error <- function(expr, text) {
  result <- tryCatch(force(expr), error = function(e) e)
  stopifnot(inherits(result,"error"), grepl(text,conditionMessage(result),fixed=TRUE))
}
d <- load_market_dashboard(".")
stopifnot(!is.null(d$diagnostics),length(d$forecast$weeks_ahead)==4,
          nrow(d$diagnostics$accuracy)==48,nrow(d$diagnostics$intervals)==32,
          nrow(d$diagnostics$scenarios)==5,
          max(d$diagnostics$accuracy$last_target)==max(d$pig$week_start))
r <- d$reference
base <- simulate_market_shock(r,0,0)
bad <- simulate_market_shock(r,-10,10)
good <- simulate_market_shock(r,10,-10)
stopifnot(abs(base$signal_kg_grain_per_kg_pig-r$ratio)<1e-8,
          abs(bad$signal_kg_grain_per_kg_pig-r$ratio*.9/1.1)<1e-8,
          abs(bad$change_vs_observed_pct-(-18.18181818181818))<1e-8,
          abs(good$signal_kg_grain_per_kg_pig-r$ratio*1.1/.9)<1e-8)
expect_error(simulate_market_shock(r,-100,0),"between -30% and +30%")
expect_error(simulate_market_shock(NULL,0,0),"No complete")
empty <- subset_dates(series_frame(d,"wheat"),as.Date(c("1991-01-01","1991-02-01")))
stopifnot(nrow(empty)==0)
stopifnot(all(series_frame(d,"pig")$unit=="EUR/100 kg"),
          all(series_frame(d,"wheat")$unit=="EUR/tonne"))
expect_error(subset_dates(series_frame(d,"pig"),as.Date(c("2026-01-12","2026-01-01"))),
             "valid date range")

# Mock a temporary incoherent snapshot: reject base mismatch, but safely hide
# stale/missing diagnostics without preventing the valid core dashboard.
root <- tempfile("market-dashboard-")
dir.create(file.path(root,"data","clean"),recursive=TRUE)
clean <- file.path(root,"data","clean")
files <- c("pig_prices.csv","feed_prices.csv","signal.csv","forecast.csv",
           "forecast_accuracy.csv","forecast_interval_diagnostics.csv","market_risk_scenarios.csv")
stopifnot(all(file.copy(file.path("data","clean",files),file.path(clean,files))))
a <- read.csv(file.path(clean,"forecast_accuracy.csv"),check.names=FALSE)
a$last_target[1] <- "2026-01-01"
write.csv(a,file.path(clean,"forecast_accuracy.csv"),row.names=FALSE)
stale <- load_market_dashboard(root)
stopifnot(is.null(stale$diagnostics),grepl("dates do not match",stale$diagnostic_message,fixed=TRUE))
unlink(file.path(clean,"forecast_accuracy.csv"))
missing <- load_market_dashboard(root)
stopifnot(is.null(missing$diagnostics),grepl("unavailable",missing$diagnostic_message))
f <- read.csv(file.path(clean,"forecast.csv"),check.names=FALSE)
f$week_start[1] <- "2026-01-01"
write.csv(f,file.path(clean,"forecast.csv"),row.names=FALSE)
expect_error(load_market_dashboard(root),"Forecast targets do not match")
unlink(root,recursive=TRUE)
message("Dashboard intelligence tests passed: snapshot, dates, diagnostic grid and scenarios.")
