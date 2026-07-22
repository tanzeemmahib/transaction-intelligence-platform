"""FastAPI routes that expose the existing analytics domain layer."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from analytics.serialization import report_export_contents, report_to_json
from web.config import WebConfigurationError, WebSettings
from web.filters import (
    AnomalyFilters,
    CustomerSort,
    FilterValidationError,
    MerchantSort,
    TransactionFilters,
)
from web.presenters import (
    present_anomalies,
    present_anomaly,
    present_customers,
    present_merchants,
    present_summary,
    present_time_series,
)
from web.schemas import (
    AnomalyPage,
    AnomalyResponse,
    CustomerPage,
    FilterOptionsResponse,
    LivenessResponse,
    MerchantPage,
    ReadinessResponse,
    SummaryResponse,
    TimeSeriesResponse,
)
from web.security import PublicDemoMiddleware
from web.service import AnalyticsService, WebDataError


STATIC_DIRECTORY = Path(__file__).with_name("static")
INDEX_PATH = STATIC_DIRECTORY / "index.html"
MAX_PAGE_SIZE = 100
ACCOUNT_FILTER_OPTION_LIMIT = 200
APP_VERSION = "1.1.0"


@dataclass
class ApplicationState:
    settings: WebSettings | None
    service: AnalyticsService | None = None
    load_error: str | None = None

    def initialize(self) -> None:
        if self.service is not None or self.load_error is not None:
            return
        if self.settings is None:
            self.load_error = "web data-source configuration is invalid"
            return
        try:
            self.service = AnalyticsService.from_settings(self.settings)
        except (WebConfigurationError, WebDataError) as error:
            self.load_error = str(error)


def _transaction_filters(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    status: str | None = Query(default=None),
    account_id: str | None = Query(default=None, max_length=64),
    merchant_id: str | None = Query(default=None, max_length=64),
    city: str | None = Query(default=None, max_length=80),
    province: str | None = Query(default=None, min_length=2, max_length=2),
    category: str | None = Query(default=None, max_length=80),
) -> TransactionFilters:
    return TransactionFilters(
        start_date=start_date,
        end_date=end_date,
        status=status,
        account_id=account_id,
        merchant_id=merchant_id,
        city=city,
        province=province,
        category=category,
    )


def _anomaly_filters(
    anomaly_type: str | None = Query(default=None, max_length=80),
    minimum_severity: str | None = Query(default=None, max_length=10),
) -> AnomalyFilters:
    return AnomalyFilters(
        anomaly_type=anomaly_type,
        minimum_severity=minimum_severity,
    )


def create_app(
    settings: WebSettings | None = None,
    *,
    service: AnalyticsService | None = None,
) -> FastAPI:
    configuration_error: str | None = None
    selected_settings = settings
    if selected_settings is None and service is not None:
        selected_settings = WebSettings(environment="test")
    elif selected_settings is None:
        try:
            selected_settings = WebSettings.from_environment()
        except (WebConfigurationError, ValueError) as error:
            configuration_error = str(error)
            selected_settings = WebSettings(environment="test")

    runtime = ApplicationState(
        settings=selected_settings,
        service=service,
        load_error=configuration_error,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        runtime.initialize()
        yield

    application = FastAPI(
        title="Transaction Intelligence API",
        version=APP_VERSION,
        description=(
            "Read-only analytics over completely synthetic Canadian transactions. "
            "Anomalies are review signals, not fraud conclusions."
        ),
        debug=selected_settings.debug,
        docs_url=None if selected_settings.environment == "production" else "/docs",
        redoc_url=None if selected_settings.environment == "production" else "/redoc",
        openapi_url=(
            None if selected_settings.environment == "production" else "/openapi.json"
        ),
        lifespan=lifespan,
    )
    application.mount("/static", StaticFiles(directory=STATIC_DIRECTORY), name="static")
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=list(selected_settings.allowed_hosts),
    )
    if selected_settings.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(selected_settings.cors_origins),
            allow_credentials=False,
            allow_methods=["GET"],
            allow_headers=["X-Request-ID"],
            expose_headers=["X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
            max_age=600,
        )
    application.add_middleware(
        PublicDemoMiddleware,
        settings=selected_settings,
        service_provider=lambda: runtime.service,
    )

    def require_service() -> AnalyticsService:
        if runtime.service is None:
            raise WebDataError(runtime.load_error or "analytics source is not ready")
        return runtime.service

    @application.exception_handler(FilterValidationError)
    async def filter_error_handler(
        request: Request, error: FilterValidationError
    ) -> JSONResponse:
        request.state.error_category = "invalid_filter"
        return JSONResponse(
            status_code=400,
            content={"detail": str(error), "request_id": request.state.request_id},
        )

    @application.exception_handler(WebDataError)
    async def data_error_handler(request: Request, error: WebDataError) -> JSONResponse:
        request.state.error_category = "data_source_unavailable"
        detail = (
            "analytics source is unavailable"
            if selected_settings.environment == "production"
            else str(error)
        )
        return JSONResponse(
            status_code=503,
            content={"detail": detail, "request_id": request.state.request_id},
        )

    @application.exception_handler(HTTPException)
    async def http_error_handler(request: Request, error: HTTPException) -> JSONResponse:
        request.state.error_category = f"http_{error.status_code}"
        return JSONResponse(
            status_code=error.status_code,
            content={"detail": error.detail, "request_id": request.state.request_id},
            headers=error.headers,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        request.state.error_category = "request_validation"
        issues = [
            {
                "field": ".".join(str(part) for part in issue["loc"] if part != "query"),
                "message": issue["msg"],
            }
            for issue in error.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Invalid request parameters",
                "errors": issues,
                "request_id": request.state.request_id,
            },
        )

    @application.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, _: Exception) -> JSONResponse:
        request.state.error_category = "unexpected_error"
        return JSONResponse(
            status_code=500,
            content={
                "detail": "unexpected server error",
                "request_id": request.state.request_id,
            },
        )

    @application.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(INDEX_PATH, media_type="text/html")

    @application.get("/health/live", response_model=LivenessResponse, tags=["health"])
    def liveness() -> LivenessResponse:
        return LivenessResponse(
            status="alive",
            version=APP_VERSION,
            build=selected_settings.build_version,
        )

    def readiness_response(request: Request) -> ReadinessResponse | JSONResponse:
        if runtime.service is None:
            request.state.error_category = "data_source_unavailable"
            return JSONResponse(
                status_code=503,
                content={
                    "status": "unavailable",
                    "version": APP_VERSION,
                    "build": selected_settings.build_version,
                    "request_id": request.state.request_id,
                },
            )
        loaded = runtime.service
        return ReadinessResponse(
            status="ready",
            version=APP_VERSION,
            build=selected_settings.build_version,
            source_type=loaded.source_type,
        )

    @application.get("/health/ready", response_model=ReadinessResponse, tags=["health"])
    def readiness(request: Request) -> ReadinessResponse | JSONResponse:
        return readiness_response(request)

    @application.get("/api/health", response_model=ReadinessResponse, tags=["health"])
    def legacy_health(request: Request) -> ReadinessResponse | JSONResponse:
        return readiness_response(request)

    @application.get("/api/summary", response_model=SummaryResponse)
    def summary(
        filters: TransactionFilters = Depends(_transaction_filters),
        analytics: AnalyticsService = Depends(require_service),
    ) -> SummaryResponse:
        return present_summary(analytics.report(filters))

    @application.get("/api/customers", response_model=CustomerPage)
    def customers(
        filters: TransactionFilters = Depends(_transaction_filters),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=MAX_PAGE_SIZE),
        sort: CustomerSort = Query(default="account_id"),
        analytics: AnalyticsService = Depends(require_service),
    ) -> CustomerPage:
        return present_customers(
            analytics.report(filters).customer_metrics,
            page=page,
            page_size=page_size,
            sort=sort,
        )

    @application.get("/api/merchants", response_model=MerchantPage)
    def merchants(
        filters: TransactionFilters = Depends(_transaction_filters),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=MAX_PAGE_SIZE),
        sort: MerchantSort = Query(default="merchant_location"),
        analytics: AnalyticsService = Depends(require_service),
    ) -> MerchantPage:
        return present_merchants(
            analytics.report(filters).merchant_metrics,
            page=page,
            page_size=page_size,
            sort=sort,
        )

    @application.get("/api/time-series", response_model=TimeSeriesResponse)
    def time_series(
        filters: TransactionFilters = Depends(_transaction_filters),
        analytics: AnalyticsService = Depends(require_service),
    ) -> TimeSeriesResponse:
        return present_time_series(analytics.report(filters))

    @application.get("/api/anomalies", response_model=AnomalyPage)
    def anomalies(
        filters: TransactionFilters = Depends(_transaction_filters),
        anomaly_filters: AnomalyFilters = Depends(_anomaly_filters),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=MAX_PAGE_SIZE),
        analytics: AnalyticsService = Depends(require_service),
    ) -> AnomalyPage:
        return present_anomalies(
            analytics.filtered_report(filters, anomaly_filters),
            page=page,
            page_size=page_size,
        )

    @application.get("/api/anomalies/{anomaly_id}", response_model=AnomalyResponse)
    def anomaly_detail(
        anomaly_id: str,
        filters: TransactionFilters = Depends(_transaction_filters),
        anomaly_filters: AnomalyFilters = Depends(_anomaly_filters),
        analytics: AnalyticsService = Depends(require_service),
    ) -> AnomalyResponse:
        report = analytics.filtered_report(filters, anomaly_filters)
        anomaly = next(
            (item for item in report.anomalies if item.anomaly_id == anomaly_id), None
        )
        if anomaly is None:
            raise HTTPException(status_code=404, detail="anomaly was not found")
        return present_anomaly(anomaly)

    @application.get("/api/filters", response_model=FilterOptionsResponse)
    def filters(
        analytics: AnalyticsService = Depends(require_service),
    ) -> FilterOptionsResponse:
        values = analytics.filter_values()
        account_ids = values["account_ids"]
        assert isinstance(account_ids, tuple)
        return FilterOptionsResponse(
            source_type=analytics.source_type,
            statuses=values["statuses"],
            account_ids=account_ids[:ACCOUNT_FILTER_OPTION_LIMIT],
            account_ids_truncated=len(account_ids) > ACCOUNT_FILTER_OPTION_LIMIT,
            merchant_ids=values["merchant_ids"],
            cities=values["cities"],
            provinces=values["provinces"],
            categories=values["categories"],
            anomaly_types=values["anomaly_types"],
            severities=values["severities"],
            minimum_date=values["minimum_date"],
            maximum_date=values["maximum_date"],
        )

    @application.get("/api/export/report.json")
    def export_json(
        filters: TransactionFilters = Depends(_transaction_filters),
        anomaly_filters: AnomalyFilters = Depends(_anomaly_filters),
        analytics: AnalyticsService = Depends(require_service),
    ) -> Response:
        content = report_to_json(analytics.filtered_report(filters, anomaly_filters))
        if len(content.encode("utf-8")) > selected_settings.max_export_bytes:
            raise HTTPException(
                status_code=413,
                detail="report exceeds the public demo export limit",
            )
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="report.json"'},
        )

    @application.get("/api/export/{report_name}.csv")
    def export_csv(
        report_name: str,
        filters: TransactionFilters = Depends(_transaction_filters),
        anomaly_filters: AnomalyFilters = Depends(_anomaly_filters),
        analytics: AnalyticsService = Depends(require_service),
    ) -> Response:
        filename = f"{report_name}.csv"
        contents = report_export_contents(
            analytics.filtered_report(filters, anomaly_filters)
        )
        if filename not in contents:
            raise HTTPException(status_code=404, detail="report export was not found")
        content = contents[filename]
        if len(content.encode("utf-8")) > selected_settings.max_export_bytes:
            raise HTTPException(
                status_code=413,
                detail="report exceeds the public demo export limit",
            )
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return application


app = create_app()
