# Base-R validation independently checks the published CSV. Forecasts are not
# substituted by historical weather or the last available expired forecast.
weather_locations <- c(roeselare="Roeselare", ghent="Ghent", turnhout="Turnhout")
weather_columns <- c("location","retrieved_utc","date","min_c","max_c","rain_mm","gust_kmh")
weather_age_hours <- function(w, now=Sys.time()) as.numeric(difftime(now,w$retrieved[1],units="hours"))

load_dashboard_weather <- function(root=".", now=Sys.time()) {
  path <- file.path(root,"data","clean","weather_forecast.csv")
  if (!file.exists(path)) return(list(rows=NULL,message="No validated weather snapshot included."))
  tryCatch({
    d <- read_dashboard_csv(path,weather_columns,"Weather outlook")
    d <- parse_dashboard_dates(d,"date","Weather outlook")
    d <- parse_dashboard_numbers(d,c("min_c","max_c","rain_mm","gust_kmh"),"Weather outlook",
                                  required=c("min_c","max_c","rain_mm","gust_kmh"))
    require_condition(length(unique(d$retrieved_utc))==1L &&
      grepl("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$",d$retrieved_utc[1]),
      "Weather retrieval times are inconsistent")
    d$retrieved <- as.POSIXct(d$retrieved_utc,format="%Y-%m-%dT%H:%M:%SZ",tz="UTC")
    require_condition(!anyNA(d$retrieved),"Invalid weather retrieval time")
    start <- as.Date(format(d$retrieved[1],"%Y-%m-%d",tz="Europe/Brussels"))
    target <- seq(start,by="day",length.out=14)
    require_condition(setequal(d$location,names(weather_locations)) && nrow(d)==42 &&
      !anyDuplicated(paste(d$location,d$date)) &&
      all(vapply(names(weather_locations),function(k)
        { days <- sort(d$date[d$location==k]); length(days)==length(target) && all(days==target) },logical(1))),
      "Incomplete weather location/date grid")
    require_condition(all(d$min_c >= -60 & d$max_c <= 60 & d$min_c <= d$max_c &
      d$rain_mm >= 0 & d$rain_mm <= 500 & d$gust_kmh >= 0 & d$gust_kmh <= 300),
      "Implausible weather values")
    require_condition(weather_age_hours(d,now)>=-0.1,"Weather retrieval date is in the future")
    list(rows=d,message="Validated Open-Meteo snapshot")
  },error=function(e) list(rows=NULL,message=paste("Weather snapshot rejected:",conditionMessage(e))))
}

active_weather <- function(weather, now=Sys.time()) {
  if(is.null(weather$rows)) return(weather)
  if(weather_age_hours(weather$rows,now)>36 || weather_age_hours(weather$rows,now) < -0.1)
    return(list(rows=NULL,message="Weather snapshot expired (36-hour freshness limit). Forecast values hidden until the next successful refresh."))
  today <- as.Date(format(now,"%Y-%m-%d",tz="Europe/Brussels"))
  weather$rows <- weather$rows[weather$rows$date>=today, ,drop=FALSE]
  if(!nrow(weather$rows)) return(list(rows=NULL,message="The weather forecast no longer covers today."))
  weather
}

weather_flags <- function(d) {
  # Transparent planning screens, NOT official alerts or animal-health advice.
  vapply(seq_len(nrow(d)),function(j) {
    flags <- c(if(d$max_c[j]>=28) "Heat",if(d$min_c[j]<=0) "Frost",
      if(d$rain_mm[j]>=15) "Precipitation",if(d$gust_kmh[j]>=60) "Wind")
    if(length(flags)) paste(flags,collapse=" · ") else "None"
  },character(1))
}
