Independent check of the pig price forecast
================

The weekly brief is built in Python. This report uses R to check the
forecast independently. It asks three questions:

1.  Does the regression model give the same errors when it is rebuilt in
    R?
2.  Do two standard time series models, ARIMA and ETS, do better?
3.  Is the improvement over a simple “last value” forecast larger than
    noise?

## 1. Data

``` r
pigs <- read.csv("pig_prices.csv")
pigs$week_start <- as.Date(pigs$week_start)
pigs <- pigs[pigs$pigClass == "E" & pigs$week_start >= as.Date("2015-11-16"), ]
pigs <- pigs[order(pigs$week_start), ]

# stop if a week is missing or repeated
stopifnot(all(diff(pigs$week_start) == 7), !anyNA(pigs$price_eur))

y <- pigs$price_eur
n <- length(y)
test_weeks <- 156            # last 3 years
horizons <- c(1, 4, 8, 12)
targets <- (n - test_weeks + 1):n
```

The series has 578 weekly prices for class E pigs, from 2015-11-16 to
2026-12-07. The last 156 weeks are used for testing.

## 2. The price-cost signal

The signal shows how many kilos of grain one kilo of pig meat can buy.
Gaps are weeks without a grain price.

``` r
signal <- read.csv("signal.csv")
signal$week_start <- as.Date(signal$week_start)

low  <- signal[which.min(signal$signal), ]
high <- signal[which.max(signal$signal), ]
marks <- rbind(low, high)
marks$label <- paste0(format(marks$week_start, "%Y-%m"), ": ",
                      sprintf("%.1f", marks$signal), " kg")
mid <- median(signal$signal, na.rm = TRUE)

ggplot(signal, aes(week_start, signal)) +
  geom_hline(yintercept = mid, linetype = "dashed", colour = "grey50") +
  geom_line(colour = "#1F5A7A", linewidth = 0.7, na.rm = TRUE) +
  geom_point(data = marks, colour = "#C0392B", size = 2.5) +
  geom_text(data = marks, aes(label = label), colour = "#C0392B",
            vjust = c(2, -1)) +
  scale_y_continuous(limits = c(0, NA), expand = expansion(mult = c(0, 0.12))) +
  labs(title = "Kilos of grain bought by one kilo of pig meat, Belgium",
       subtitle = sprintf("Dashed line: median (%.1f kg)", mid),
       x = NULL, y = "kg of grain",
       caption = "Source: European Commission, Agri-food Data Portal") +
  theme_minimal(base_size = 12)
```

![](validation_files/figure-gfm/signal-chart-1.png)<!-- -->

## 3. Forecasts

Every forecast uses only prices that were known at that moment.

**Last value** assumes that the price stays the same.

**Regression** is the Python model, rebuilt here with `lm()`.

``` r
week <- as.POSIXlt(pigs$week_start)$yday + 1
angle <- 2 * pi * week / 365.25
year_avg <- as.numeric(stats::filter(y, rep(1 / 52, 52), sides = 1))

X <- data.frame(
  change_1w   = c(NA, diff(y, 1)),
  change_4w   = c(rep(NA, 4), diff(y, 4)),
  vs_year_avg = y - year_avg,
  season_sin  = sin(angle),
  season_cos  = cos(angle)
)

regression_forecast <- function(now, h) {
  past <- 53:(now - h)                      # outcomes already known "now"
  train <- cbind(X[past, ], change = y[past + h] - y[past])
  fit <- lm(change ~ ., data = train)
  y[now] + unname(predict(fit, X[now, ]))
}
```

**ARIMA and ETS** are chosen automatically, using only prices from
before the test period. The type of model then stays fixed, while its
parameters are estimated again every week. Neither model has a yearly
season here, because both handle a 52-week season poorly.

``` r
before_test <- y[1:(n - test_weeks - max(horizons) + 1)]

arima_start <- auto.arima(before_test, seasonal = FALSE)
arima_order <- arimaorder(arima_start)[1:3]
arima_drift <- "drift" %in% names(coef(arima_start))
arima_mean  <- "intercept" %in% names(coef(arima_start))

ets_start <- ets(before_test)
ets_type  <- paste(ets_start$components[1:3], collapse = "")
ets_damped <- as.logical(ets_start$components[4])

arima_fc <- ets_fc <- matrix(NA, nrow = n, ncol = max(horizons))
for (now in (n - test_weeks - max(horizons) + 1):(n - 1)) {
  known <- y[1:now]
  a <- Arima(known, order = arima_order, include.drift = arima_drift,
             include.mean = arima_mean, method = "ML")
  e <- ets(known, model = ets_type, damped = ets_damped)
  arima_fc[now, ] <- forecast(a, h = max(horizons))$mean
  ets_fc[now, ]   <- forecast(e, h = max(horizons))$mean
}
```

Chosen models: ARIMA(1,1,0) and ETS(A,A,N) with a damped trend.

## 4. Results

``` r
errors <- lapply(horizons, function(h) {
  now <- targets - h
  data.frame(
    last_value = y[targets] - y[now],
    regression = y[targets] - sapply(now, regression_forecast, h = h),
    arima      = y[targets] - arima_fc[cbind(now, h)],
    ets        = y[targets] - ets_fc[cbind(now, h)]
  )
})
mae <- t(sapply(errors, function(e) colMeans(abs(e))))
```

Average error in EUR per 100 kg (lower is better):

| Weeks ahead | Last value | Regression | ARIMA |   ETS |
|------------:|-----------:|-----------:|------:|------:|
|           1 |       2.15 |       2.22 |  2.15 |  2.26 |
|           4 |       7.49 |       6.84 |  7.02 |  7.44 |
|           8 |      12.72 |      10.46 | 12.29 | 12.93 |
|          12 |      15.56 |      12.03 | 15.32 | 16.17 |

**Check passed:** the R regression gives the same average errors as the
Python model.

![](validation_files/figure-gfm/mae-chart-1.png)<!-- -->

## 5. Is the improvement larger than noise?

The Diebold-Mariano test compares each model with “last value”. A
positive value means that the model has smaller errors. The version used
here includes a small-sample correction, so its values are slightly
different from the simpler Python calculation.

``` r
dm_row <- function(i, model) {
  test <- dm.test(errors[[i]]$last_value, errors[[i]][[model]],
                  h = horizons[i], power = 1, varestimator = "bartlett")
  data.frame(weeks = horizons[i], model = model,
             gain = 100 * (1 - mae[i, model] / mae[i, "last_value"]),
             dm = unname(test$statistic), p = test$p.value)
}
dm <- do.call(rbind, lapply(seq_along(horizons), function(i)
  do.call(rbind, lapply(c("regression", "arima", "ets"), dm_row, i = i))))
```

| Weeks ahead | Model      | Better than last value by | DM statistic | p-value |
|------------:|:-----------|--------------------------:|-------------:|--------:|
|           1 | Regression |                     -3.3% |        -0.61 |   0.545 |
|           1 | ARIMA      |                     -0.1% |        -0.03 |   0.977 |
|           1 | ETS        |                     -5.2% |        -0.85 |   0.399 |
|           4 | Regression |                      8.7% |         1.25 |   0.213 |
|           4 | ARIMA      |                      6.3% |         2.10 |   0.037 |
|           4 | ETS        |                      0.7% |         0.13 |   0.900 |
|           8 | Regression |                     17.7% |         1.87 |   0.064 |
|           8 | ARIMA      |                      3.4% |         1.56 |   0.121 |
|           8 | ETS        |                     -1.7% |        -0.26 |   0.791 |
|          12 | Regression |                     22.7% |         1.85 |   0.066 |
|          12 | ARIMA      |                      1.6% |         0.72 |   0.474 |
|          12 | ETS        |                     -3.9% |        -0.53 |   0.600 |

## 6. Conclusion

- **1 week ahead:** no model beats last value.
- **4 weeks ahead:** the regression has the smallest error, 8.7% below
  last value. The difference is not statistically significant at the 5%
  level (p = 0.213).
- **8 weeks ahead:** the regression has the smallest error, 17.7% below
  last value. The difference is not statistically significant at the 5%
  level (p = 0.064).
- **12 weeks ahead:** the regression has the smallest error, 22.7% below
  last value. The difference is not statistically significant at the 5%
  level (p = 0.066).

**How to read this**

- The test period has only about 13 separate 12-week periods, so the
  p-values are a guide, not proof.
- Several models and distances are compared at once, which makes a lucky
  result more likely.
- The regression knows the time of year. ARIMA and ETS do not.
- Choosing the best model from this table and quoting its error would be
  too optimistic. A fair choice needs new data.
