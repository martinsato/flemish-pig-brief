source("scripts/time_series_analysis.R")
series <- load_ts_prices("data/clean/pig_prices.csv")
n <- nrow(series)
s <- ts_splits(n)
stopifnot(length(s$validation)==13L, length(s$test)==13L,
          max(s$validation)+12==min(s$test), max(s$test)+12==n)
# A missing calendar week or wrong unit must be rejected.
bad <- read.csv("data/clean/pig_prices.csv",stringsAsFactors=FALSE)
tmp <- tempfile(fileext=".csv")
idx <- which(bad$pigClass=="E" & bad$week_start=="2020-01-06")
stopifnot(length(idx)==1)
write.csv(bad[-idx,],tmp,row.names=FALSE)
stopifnot(inherits(try(load_ts_prices(tmp),silent=TRUE),"try-error"))
bad$unit[idx] <- "TONNES"
write.csv(bad,tmp,row.names=FALSE)
stopifnot(inherits(try(load_ts_prices(tmp),silent=TRUE),"try-error"))
unlink(tmp)
# Validation-only policy: test scores cannot change the selected model;
# incomplete validation candidates are excluded even if their MAE is low.
a <- expand.grid(phase=c("validation","test"),weeks_ahead=TS_HORIZONS,
                 model=TS_MODELS,stringsAsFactors=FALSE)
a$complete <- TRUE
a$mae_eur_100kg <- ifelse(a$model=="arima_110",1,2)
a$mae_eur_100kg[a$phase=="test" & a$model=="naive"] <- 0
a$mae_eur_100kg[a$phase=="validation" & a$model=="sarima_110_100_52"] <- .1
a$complete[a$phase=="validation" & a$model=="sarima_110_100_52"] <- FALSE
pick <- ts_select(a)
stopifnot(all(pick$model=="arima_110"))
a$mae_eur_100kg[a$phase=="test"] <- seq_len(sum(a$phase=="test"))
stopifnot(identical(pick,ts_select(a)))
# Exact ties select the first predeclared candidate.
a$mae_eur_100kg[a$phase=="validation"] <- 2
stopifnot(all(ts_select(a)$model=="naive"))
# Fit on prefixes only. Altering observations after the origin cannot affect
# the predictions when the input to the forecaster is the observed prefix.
ix <- seq_len(min(s$validation))
a <- fit_ts_origin(series$price_eur[ix],series$week_start[ix])
modified <- series
modified$price_eur[-ix] <- modified$price_eur[-ix]+1000
b <- fit_ts_origin(modified$price_eur[ix],modified$week_start[ix])
for(model in TS_MODELS) {
  stopifnot(identical(a[[model]]$status,b[[model]]$status),
            isTRUE(all.equal(a[[model]]$point,b[[model]]$point,tolerance=1e-10)))
}
stopifnot(all(vapply(a[TS_MODELS[1:3]],function(x) x$status=="ok",logical(1))))
cat("Week 7 R tests passed: dates, input validation, validation-only selection, tie handling and prefix isolation.\n")
