source("R/dashboard_data.R")
source("R/dashboard_intelligence.R")
source("R/dashboard_weather.R")
root <- tempfile()
dir.create(file.path(root,"data","clean"),recursive=TRUE)
path <- file.path(root,"data","clean","weather_forecast.csv")
stopifnot(is.null(load_dashboard_weather(root)$rows))
now <- as.POSIXct("2026-12-24 23:30:00",tz="UTC")
d <- expand.grid(location=names(weather_locations),date=seq(as.Date("2026-12-25"),length.out=14,by="day"))
d$retrieved_utc <- "2026-12-24T23:30:00Z"
d$min_c <- -1;d$max_c <- 8;d$rain_mm <- 3;d$gust_kmh <- 31
write.csv(d,path,row.names=FALSE)
w <- load_dashboard_weather(root,now)
if(is.null(w$rows)) stop(w$message)
stopifnot(nrow(w$rows)==42,nrow(active_weather(w,now)$rows)==42,
          is.null(active_weather(w,now+37*3600)$rows),
          all(weather_flags(w$rows)=="Frost"))
d$min_c[1] <- 100
write.csv(d,path,row.names=FALSE)
stopifnot(is.null(load_dashboard_weather(root,now)$rows))
unlink(root,recursive=TRUE)
cat("Weather loader and expiry tests passed.\n")
