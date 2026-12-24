# Week 7: reproducible time series forecasting in R.
# Standalone CLI; not sourced or used by the Shiny application.
# Rscript scripts/time_series_analysis.R [data/clean] [output-directory]
TS_HORIZONS <- c(1L, 4L, 8L, 12L)
TS_MODELS <- c("naive", "seasonal_naive", "production",
               "arima_110", "arima_011", "sarima_110_100_52")
TS_ORDERS <- list(arima_110=c(1L,1L,0L), arima_011=c(0L,1L,1L),
                  sarima_110_100_52=c(1L,1L,0L))
TS_START <- as.Date("2015-11-16")

load_ts_prices <- function(path) {
  d <- read.csv(path, stringsAsFactors=FALSE)
  if (!all(c("week_start","pigClass","price_eur","unit") %in% names(d)))
    stop("Missing required Class E input columns")
  d <- d[which(d$pigClass == "E"), ]
  d$week_start <- as.Date(d$week_start, format="%Y-%m-%d")
  if (anyNA(d$week_start)) stop("Invalid Class E date")
  d <- d[d$week_start >= TS_START, ]
  d <- d[order(d$week_start), ]
  if (nrow(d) < 400L || d$week_start[1] != TS_START ||
      anyDuplicated(d$week_start) || any(diff(d$week_start) != 7) ||
      !all(format(d$week_start,"%u") == "1") ||
      anyNA(d$unit) || !all(d$unit == "100 KG") ||
      !is.numeric(d$price_eur) || any(!is.finite(d$price_eur) | d$price_eur <= 0))
    stop("Require complete positive Monday Class E prices in EUR/100 kg since 2015-11-16")
  d[,c("week_start","price_eur")]
}

# 13 origins in each phase, spaced four weeks apart. The final validation
# target is observable at the first test origin, not after it.
ts_splits <- function(n) {
  if (n < 400L) stop("Insufficient weekly history")
  test <- seq.int(n-60L, n-12L, by=4L)
  validation <- test-60L
  stopifnot(length(test)==13L, length(validation)==13L,
            max(validation)+max(TS_HORIZONS)==min(test))
  list(validation=validation, test=test)
}

# Existing direct-regression baseline, reconstructed only from each observed prefix.
production_points <- function(y, dates, horizons=TS_HORIZONS) {
  n <- length(y)
  angle <- 2*pi*(as.POSIXlt(dates,tz="UTC")$yday+1)/365.25
  year_mean <- as.numeric(stats::filter(y, rep(1/52,52), sides=1))
  X <- cbind(1,c(NA_real_,diff(y)), c(rep(NA_real_,4),diff(y,lag=4)),
             y-year_mean, sin(angle), cos(angle))
  vapply(horizons,function(h) {
    if (h==1L) return(y[n])
    ix <- seq.int(53L,n-h)
    fit <- lm.fit(X[ix,,drop=FALSE],y[ix+h]-y[ix])
    if (fit$rank != ncol(X)) stop("Production benchmark rank deficient")
    y[n]+sum(X[n,]*fit$coefficients)
  },numeric(1))
}

# Forecast log prices, exponentiate for median-scale point forecasts in EUR.
# CSS used consistently for the fixed model candidates (no IC comparison).
fit_ts_candidate <- function(y, model, horizons=TS_HORIZONS) {
  failure <- function(message) list(point=rep(NA_real_,length(horizons)),
                                     status="failed", detail=message, fit=NULL)
  notices <- character()
  tryCatch(withCallingHandlers({
    seasonal <- if (model=="sarima_110_100_52") c(1L,0L,0L) else c(0L,0L,0L)
    fit <- stats::arima(log(y), order=TS_ORDERS[[model]],
                        seasonal=list(order=seasonal,period=52L),
                        include.mean=FALSE, method="CSS",
                        optim.control=list(maxit=300L))
    if (fit$code != 0L || any(!is.finite(fit$coef)) ||
        any(abs(fit$coef)>=1) || !is.finite(fit$sigma2) || fit$sigma2<=0)
      return(failure("Nonconvergent, nonstationary/noninvertible or degenerate fit"))
    predicted <- exp(as.numeric(predict(fit,n.ahead=max(horizons),se.fit=FALSE))[horizons])
    if (any(!is.finite(predicted) | predicted<=0)) return(failure("Invalid forecast"))
    list(point=predicted,status="ok",detail=paste(notices,collapse="; "),fit=fit)
  }, warning=function(w) {
    notices <<- c(notices,conditionMessage(w))
    invokeRestart("muffleWarning")
  }), error=function(e) failure(conditionMessage(e)))
}

fit_ts_origin <- function(y, dates, horizons=TS_HORIZONS) {
  n <- length(y)
  ok <- function(point) {
    if (any(!is.finite(point))) stop("Nonfinite benchmark")
    list(point=point,status="ok",detail="",fit=NULL)
  }
  ans <- list(naive=ok(rep(y[n],length(horizons))),
              seasonal_naive=ok(y[n+horizons-52L]),
              production=ok(production_points(y,dates,horizons)))
  for (model in names(TS_ORDERS)) ans[[model]] <- fit_ts_candidate(y,model,horizons)
  ans
}

ts_backtest <- function(series, splits=ts_splits(nrow(series))) {
  rows <- list()
  for (phase in names(splits)) {
    for (origin in splits[[phase]]) {
      # Never pass actual future values into any forecast function.
      fits <- fit_ts_origin(series$price_eur[seq_len(origin)],series$week_start[seq_len(origin)])
      for (model in TS_MODELS) {
        fit <- fits[[model]]
        targets <- origin+TS_HORIZONS
        rows[[length(rows)+1L]] <- data.frame(
          phase=phase, model=model, origin_week=as.character(series$week_start[origin]),
          target_week=as.character(series$week_start[targets]), weeks_ahead=TS_HORIZONS,
          training_n=origin, forecast_eur_100kg=fit$point,
          actual_eur_100kg=series$price_eur[targets], status=fit$status,
          detail=fit$detail, stringsAsFactors=FALSE)
      }
    }
  }
  do.call(rbind,rows)
}

ts_accuracy <- function(rows) {
  out <- list()
  for (phase in c("validation","test")) for (h in TS_HORIZONS) {
    base <- rows[rows$phase==phase & rows$weeks_ahead==h & rows$model=="naive",]
    base_mae <- mean(abs(base$forecast_eur_100kg-base$actual_eur_100kg))
    for (model in TS_MODELS) {
      r <- rows[rows$phase==phase & rows$weeks_ahead==h & rows$model==model,]
      good <- r$status=="ok" & is.finite(r$forecast_eur_100kg)
      complete <- sum(good)==nrow(r) && nrow(r)==13L
      errors <- r$forecast_eur_100kg-r$actual_eur_100kg
      out[[length(out)+1L]] <- data.frame(phase=phase,weeks_ahead=h,model=model,
        n_expected=nrow(r), n_success=sum(good), complete=complete,
        mae_eur_100kg=if(complete) mean(abs(errors)) else NA_real_,
        rmse_eur_100kg=if(complete) sqrt(mean(errors^2)) else NA_real_,
        bias_eur_100kg=if(complete) mean(errors) else NA_real_,
        mae_skill_pct=if(complete && base_mae>0) 100*(1-mean(abs(errors))/base_mae) else NA_real_)
    }
  }
  do.call(rbind,out)
}

# Validation MAE only; in exact ties choose the earlier predeclared candidate.
# The result is fixed before scoring the later test origins.
ts_select <- function(accuracy) {
  do.call(rbind,lapply(TS_HORIZONS,function(h) {
    eligible <- accuracy[accuracy$phase=="validation" & accuracy$weeks_ahead==h &
                           accuracy$complete & is.finite(accuracy$mae_eur_100kg),]
    if (!nrow(eligible)) stop("No eligible validation model")
    winner <- eligible[order(eligible$mae_eur_100kg,match(eligible$model,TS_MODELS)),][1,]
    data.frame(weeks_ahead=h,model=winner$model,validation_mae_eur_100kg=winner$mae_eur_100kg)
  }))
}

ts_stationarity <- function(series, initial_n) {
  if (!requireNamespace("urca",quietly=TRUE)) stop("Install urca version 1.3-4")
  if (as.character(utils::packageVersion("urca")) != "1.3.4") stop("Expected urca 1.3-4")
  z <- log(series$price_eur[seq_len(initial_n)])
  end <- as.character(series$week_start[initial_n])
  out <- list()
  # Fixed lag sensitivity; deterministic choices predeclared, not tuned using test data.
  for (name in c("log_price","log_first_difference")) {
    x <- if (name=="log_price") z else diff(z)
    for (k in c(4L,12L)) {
      a <- urca::ur.df(x,type="drift",lags=k,selectlags="Fixed")
      stat <- as.numeric(a@teststat[1,"tau2"])
      critical <- as.numeric(a@cval["tau2","5pct"])
      out[[length(out)+1L]] <- data.frame(transformation=name,test="ADF (intercept)",
        null="unit root",lag=k,statistic=stat,critical_5pct=critical,reject_5pct=stat<critical,
        n=length(x),development_end=end)
    }
    # KPSS uses explicit bandwidth sensitivity with identical deterministic component.
    for (k in c(4L,12L)) {
      a <- urca::ur.kpss(x,type="mu",use.lag=k)
      stat <- as.numeric(a@teststat)
      critical <- as.numeric(a@cval[1,"5pct"])
      out[[length(out)+1L]] <- data.frame(transformation=name,test="KPSS (level)",
        null="level stationarity",lag=k,statistic=stat,critical_5pct=critical,reject_5pct=stat>critical,
        n=length(x),development_end=end)
    }
  }
  # Separate specification allowing the intercept and trend to change at one unknown date.
  za <- urca::ur.za(z,model="both",lag=4L)
  stat <- as.numeric(za@teststat)
  critical <- as.numeric(za@cval[2L]) # documented ordering: 1%, 5%, 10%
  bp <- as.integer(za@bpoint)
  stopifnot(length(bp)==1L, bp>1L, bp<=initial_n, is.finite(stat),is.finite(critical))
  list(tests=do.call(rbind,out), break_test=data.frame(
    test="Zivot-Andrews (intercept and trend)",null="unit root without break",lag=4L,
    statistic=stat,critical_5pct=critical,reject_5pct=stat<critical,
    candidate_break_week=as.character(series$week_start[bp]),development_end=end))
}

ts_residuals <- function(fits, series) {
  rows <- list()
  diagnostics <- list()
  coefficients <- list()
  for (model in names(TS_ORDERS)) {
    f <- fits[[model]]
    if (f$status!="ok") {
      diagnostics[[length(diagnostics)+1L]] <- data.frame(model=model,status="failed",
          n=0L,lag=26L,fitdf=NA_integer_,ljung_box_stat=NA_real_,p_value=NA_real_,detail=f$detail)
      next
    }
    # Same 53-week burn-in for all fits to exclude initialization at lag 52 + d.
    innov <- as.numeric(f$fit$residuals)
    stopifnot(length(innov)==nrow(series))
    ix <- seq.int(54L,length(innov))
    ix <- ix[is.finite(innov[ix])]
    z <- innov[ix]
    fitdf <- length(f$fit$coef)
    lb <- Box.test(z,lag=26L,type="Ljung-Box",fitdf=fitdf)
    diagnostics[[length(diagnostics)+1L]] <- data.frame(model=model,status="ok",n=length(z),lag=26L,
       fitdf=fitdf,ljung_box_stat=as.numeric(lb$statistic),p_value=lb$p.value,detail=f$detail)
    rows[[length(rows)+1L]] <- data.frame(model=model,week_start=as.character(series$week_start[ix]),
                                         log_innovation=z)
    coefficients[[length(coefficients)+1L]] <- data.frame(model=model,term=names(f$fit$coef),
                                                        estimate=as.numeric(f$fit$coef))
  }
  list(diagnostics=do.call(rbind,diagnostics),
       innovations=if(length(rows)) do.call(rbind,rows) else data.frame(model=character(),week_start=character(),log_innovation=numeric()),
       coefficients=if(length(coefficients)) do.call(rbind,coefficients) else data.frame(model=character(),term=character(),estimate=numeric()))
}

ts_development <- function(series, initial_n) {
  z <- log(series$price_eur[seq_len(initial_n)])
  stl_result <- stl(ts(z,frequency=52),s.window="periodic",robust=TRUE)
  components <- as.data.frame(stl_result$time.series)
  decomposition <- data.frame(week_start=as.character(series$week_start[seq_len(initial_n)]),
    log_price=z,seasonal=components$seasonal,trend=components$trend,remainder=components$remainder)
  correlations <- do.call(rbind,lapply(c("log_price","log_first_difference"),function(name) {
    y <- if (name=="log_price") z else diff(z)
    a <- acf(y,lag.max=60,plot=FALSE)
    p <- pacf(y,lag.max=60,plot=FALSE)
    data.frame(transformation=name,lag_weeks=1:60,acf=as.numeric(a$acf)[-1],
               pacf=as.numeric(p$acf),approx_iid_limit=1.96/sqrt(length(y)))
  }))
  list(decomposition=decomposition,correlations=correlations)
}

write_ts <- function(d, out, file) write.csv(d,file.path(out,file),row.names=FALSE,na="")

ts_report <- function(series, splits, stationarity, accuracy, selected, latest, residuals, out) {
  train_end <- series$week_start[min(splits$validation)]
  test_start <- series$week_start[min(splits$test)]
  fmt <- function(x) ifelse(is.na(x),"—",sprintf("%.2f",x))
  md <- c("# Advanced time series analysis — Belgian Class E pig prices","",
    paste0("Source: validated Belgian Class E quotations, EUR/100 kg carcass, ",
           series$week_start[1]," to ",tail(series$week_start,1)," (",nrow(series)," weeks)."),
    paste0("R ",getRversion(),"; urca ",utils::packageVersion("urca"),"."),
    "",
    "## Chronological design",
    "",
    paste0("- Initial development ends ",train_end,"; ADF, KPSS, STL, ACF/PACF and the break test use only this prefix."),
    paste0("- Validation: 13 expanding-window forecast origins, every four weeks, from ",train_end,
           " through ",series$week_start[max(splits$validation)],"."),
    paste0("- Final test: 13 origins from ",test_start," through ",series$week_start[max(splits$test)],
           "; all validation targets are known at the first test origin."),
    "- Horizons: 1, 4, 8 and 12 weeks; origins are shared by all methods. Each model sees only the observed prefix. Scores are in EUR/100 kg.",
    "- Fixed candidates: last value, 52-week seasonal naive, existing production benchmark, ARIMA(1,1,0), ARIMA(0,1,1), and SARIMA(1,1,0)(1,0,0)[52]. ARIMA-family models are fit by conditional sum of squares (CSS) on log prices; exponentiated log forecasts are median-scale points, not bias-adjusted means.",
    "- Select the lowest validation MAE per horizon (predeclared model order breaks exact ties). Then report the selected model's untouched test score, even if another model performs better after the fact. No in-sample AIC ranking across transformations or models.",
    "- A failed fit is recorded, never silently replaced. A model missing any of the 13 validation predictions at a horizon is ineligible; incomplete test scores are not compared.",
    "",
    "## Development-sample stationarity diagnostics",
    "",
    "| Transformation | Test | Lag | Statistic | 5% critical value | Decision |",
    "|---|---|---:|---:|---:|---|")
  for (i in seq_len(nrow(stationarity$tests))) {
    s <- stationarity$tests[i,]
    md <- c(md,sprintf("| %s | %s | %d | %.4f | %.4f | %s |",
      s$transformation,s$test,s$lag,s$statistic,s$critical_5pct,
      if(s$reject_5pct) "Reject null" else "Do not reject null"))
  }
  b <- stationarity$break_test
  md <- c(md,"","ADF null: unit root. KPSS null: level stationarity. Failure to reject is not proof; lag sensitivity and conflicting results must be reported.",
    "The Zivot-Andrews test permits one unknown intercept/trend break under the alternative.",
    sprintf("Candidate break week: **%s**; statistic %.4f, 5%% critical value %.4f: %s unit-root null.",
       b$candidate_break_week,b$statistic,b$critical_5pct,if(b$reject_5pct) "reject" else "do not reject"),
    "This candidate is not a causal event attribution or a demonstrated break when the null is not rejected.",
    "",
    "## Validation-selected forecasting policy","",
    "| Horizon | Selected by validation | Validation MAE | Test MAE | Naive test MAE | Test skill (%) |",
    "|---:|---|---:|---:|---:|---:|")
  for (i in seq_len(nrow(selected))) {
    s <- selected[i,]
    a <- accuracy[accuracy$phase=="test" & accuracy$weeks_ahead==s$weeks_ahead & accuracy$model==s$model,]
    naive <- accuracy[accuracy$phase=="test" & accuracy$weeks_ahead==s$weeks_ahead & accuracy$model=="naive",]
    md <- c(md,sprintf("| %dw | %s | %s | %s | %s | %s |",s$weeks_ahead,s$model,
        fmt(s$validation_mae_eur_100kg),fmt(a$mae_eur_100kg),fmt(naive$mae_eur_100kg),fmt(a$mae_skill_pct)))
  }
  failed <- sum(accuracy$n_expected - accuracy$n_success)
  md <- c(md,"",paste0("Failed model-horizon forecasts across both phases: ",failed," of ",sum(accuracy$n_expected),"."),
          "Skill = 100 × (1 − model MAE / naive MAE); negative means worse than naive.",
          "The complete validation and test tables include all models, MAE, RMSE, signed bias, and success counts. Overlapping forecast horizons and small test samples preclude claims of statistical superiority.",
          "","## Latest research forecasts (refit on all observed prices)","",
          "| Target week | Horizon | Validation-selected model | Point (EUR/100 kg) | Status |",
          "|---|---:|---|---:|---|")
  for(i in seq_len(nrow(latest))) {
    l <- latest[i,]
    md <- c(md,sprintf("| %s | %dw | %s | %s | %s |",l$target_week,l$weeks_ahead,l$model,
                         fmt(l$forecast_eur_100kg),l$status))
  }
  md <- c(md,"","These are companion research point forecasts only, not replacements for the existing production forecast or published intervals.",
          "","## Full-sample ARIMA-family residual checks","",
          "| Model | Status | Residuals | Ljung-Box lag | p-value |",
          "|---|---|---:|---:|---:|")
  for(i in seq_len(nrow(residuals$diagnostics))) {
    d <- residuals$diagnostics[i,]
    md <- c(md,sprintf("| %s | %s | %d | %d | %s |",d$model,d$status,d$n,d$lag,
                       ifelse(is.na(d$p_value),"—",formatC(d$p_value,digits=4,format="g"))))
  }
  md <- c(md,"","Log-scale innovations exclude the first 53 weeks; Ljung-Box at lag 26 adjusts degrees of freedom for estimated AR/MA parameters. Non-rejection is not proof of white noise.",
          "The seasonal period of 52 weeks approximates a year (ISO years can have 53 weeks). STL is descriptive, not a component of the backtest. The approximate ACF/PACF bands assume white noise; multiple lag comparisons are exploratory.",
          "Prices are national weekly quotes; this is a univariate analysis, not a causal feed-price or policy model. Model uncertainty and structural change remain.",
          "","![Development diagnostics](ts_development.png)","","![Forecast model comparison](ts_forecasts.png)",
          "","Methods: [urca documentation](https://cran.r-project.org/package=urca); [R stats ARIMA](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/arima.html).")
  writeLines(md,file.path(out,"ts_analysis.md"),useBytes=TRUE)
}

ts_charts <- function(series, development, selected, accuracy, out) {
  d <- development$decomposition
  png(file.path(out,"ts_development.png"),width=1300,height=950,res=120)
  old <- par(mfrow=c(2,2),mar=c(4.2,4.2,2.7,1),oma=c(0,0,2,0))
  plot(as.Date(d$week_start),d$log_price,type="l",col="#176b4d",xlab="Development period",
       ylab="Log(EUR/100 kg)",main="Log Class E price")
  lines(as.Date(d$week_start),d$trend,col="#bc6d34",lwd=2)
  legend("topright",legend=c("Observed","STL trend"),col=c("#176b4d","#bc6d34"),lty=1,bty="n",cex=.8)
  plot(as.Date(d$week_start),d$seasonal,type="l",col="#52778a",xlab="Development period",
       ylab="Log seasonal component",main="STL seasonality (52 weeks)")
  v <- development$correlations[development$correlations$transformation=="log_first_difference",]
  for (name in c("acf","pacf")) {
    bound <- v$approx_iid_limit[1]
    plot(v$lag_weeks,v[[name]],type="h",lwd=2,col="#176b4d",ylim=range(c(v[[name]],-bound,bound,0)),
         xlab="Lag (weeks)",ylab=toupper(name),main=paste(toupper(name),"of first log differences"))
    abline(h=c(-bound,0,bound),lty=c(2,1,2),col=c("grey50","grey70","grey50"))
  }
  mtext("Initial development sample only",outer=TRUE,font=2,cex=1.25)
  par(old); dev.off()
  png(file.path(out,"ts_forecasts.png"),width=1250,height=800,res=120)
  old <- par(mfrow=c(2,2),mar=c(5,6.8,2.4,1),oma=c(0,0,2,0))
  for(h in TS_HORIZONS) {
    a <- accuracy[accuracy$phase=="test" & accuracy$weeks_ahead==h,]
    val <- a$mae_eur_100kg
    labels <- c("Last value","Seasonal naive","Production","ARIMA 110","ARIMA 011","SARIMA 110/100")
    finite <- val[is.finite(val)]
    xmax <- max(c(1,finite))*1.22
    pos <- barplot(ifelse(is.finite(val),val,0),names.arg=labels,horiz=TRUE,las=1,
          col=ifelse(a$model==selected$model[selected$weeks_ahead==h],"#176b4d","#a0adab"),
          xlim=c(0,xmax),main=paste(h,"week horizon"),xlab="Test MAE (EUR/100 kg)",cex.names=.79)
    text(ifelse(is.finite(val),val,0)+xmax*.02,pos,labels=ifelse(is.finite(val),sprintf("%.2f",val),"NA"),
         adj=0,cex=.72)
  }
  mtext("Held-out forecasting errors | green = selected on validation",outer=TRUE,font=2,cex=1.2)
  par(old); dev.off()
}

run_time_series <- function(root="data/clean", out=root) {
  dir.create(out,recursive=TRUE,showWarnings=FALSE)
  series <- load_ts_prices(file.path(root,"pig_prices.csv"))
  splits <- ts_splits(nrow(series))
  development <- ts_development(series,min(splits$validation))
  stationarity <- ts_stationarity(series,min(splits$validation))
  rows <- ts_backtest(series,splits)
  accuracy <- ts_accuracy(rows)
  selected <- ts_select(accuracy)
  fits <- fit_ts_origin(series$price_eur,series$week_start)
  latest <- do.call(rbind,lapply(seq_len(nrow(selected)),function(i) {
    h <- selected$weeks_ahead[i]; model <- selected$model[i]; fit <- fits[[model]]
    data.frame(origin_week=as.character(tail(series$week_start,1)),
      target_week=as.character(tail(series$week_start,1)+7*h),weeks_ahead=h,model=model,
      forecast_eur_100kg=fit$point[match(h,TS_HORIZONS)],status=fit$status)
  }))
  residuals <- ts_residuals(fits,series)
  outputs <- list(ts_stationarity=stationarity$tests,ts_break_test=stationarity$break_test,
    ts_decomposition=development$decomposition,ts_acf_pacf=development$correlations,
    ts_backtest=rows,ts_accuracy=accuracy,ts_selected=selected,ts_latest=latest,
    ts_residual_diagnostics=residuals$diagnostics,ts_innovations=residuals$innovations,
    ts_coefficients=residuals$coefficients)
  for(name in names(outputs)) write_ts(outputs[[name]],out,paste0(name,".csv"))
  ts_charts(series,development,selected,accuracy,out)
  ts_report(series,splits,stationarity,accuracy,selected,latest,residuals,out)
  writeLines(capture.output(sessionInfo()),file.path(out,"ts_session.txt"))
  cat("Week 7 analysis complete:",nrow(rows),"forecast rows;",nrow(series),"observations\n")
  invisible(outputs)
}

if(sys.nframe()==0L) {
  args <- commandArgs(trailingOnly=TRUE)
  if(length(args)>2L) stop("Usage: Rscript scripts/time_series_analysis.R [data/clean] [output-directory]")
  root <- if(length(args)) args[1] else "data/clean"
  out <- if(length(args)==2L) args[2] else root
  run_time_series(root,out)
}
