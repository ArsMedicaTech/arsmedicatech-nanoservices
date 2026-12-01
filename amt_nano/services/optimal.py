"""
Optimal Service Module

Optimal is an API for solving optimization problems using various solvers.

Solvers (``OptimalMetadata.solver``):
* ``"scipy_slsqp"`` -- continuous nonlinear problems (local optimum).
* ``"pulp_cbc"``    -- linear and mixed-integer linear problems (global optimum); variables may
  carry ``"type": "integer"`` or ``"binary"``.
"""

from typing import Any, Dict, List, Optional

from settings import logger

DEFAULT_OPTIMAL_URL = "https://optimal.apphosting.services/optimize"


class OptimalServiceError(Exception):
    """
    Raised when the Optimal API returns a non-200 response.

    ``details`` holds the list of validation problems the API reports for a 400.
    """

    def __init__(self, status_code: int, body: Any) -> None:
        self.status_code = status_code
        self.body = body
        self.details: List[str] = []
        message = body
        if isinstance(body, dict):
            message = body.get("error", body)
            details = body.get("details")
            if isinstance(details, list):
                self.details = [str(d) for d in details]
        text = f"Optimal service error: {status_code} - {message}"
        if self.details and "; ".join(self.details) != str(message):
            text += " (" + "; ".join(self.details) + ")"
        super().__init__(text)


class OptimalMetadata:
    """
    Metadata for the optimization problem.
    """

    def __init__(self, problem_id: str, solver: str, sense: str) -> None:
        """
        Initializes the metadata for the optimization problem.
        :param problem_id: The unique identifier for the optimization problem.
        :param solver: The solver to be used, e.g., 'scipy_slsqp' or 'pulp_cbc'.
        :param sense: The sense of the optimization problem, e.g., 'minimize' or 'maximize'.
        """
        self.problem_id = problem_id
        self.solver = solver
        self.sense = sense

    def to_dict(self) -> Dict[str, Any]:
        """
        Converts the metadata to a dictionary format.
        :return: dict: A dictionary representation of the metadata.
        """
        return {
            "problem_id": self.problem_id,
            "solver": self.solver,
            "sense": self.sense,
        }


class OptimalSchema:
    """
    Schema for the optimization problem to be sent to the Optimal service.
    """

    def __init__(
        self,
        meta: OptimalMetadata,
        variables: List[Dict[str, Any]],
        parameters: Dict[str, Any],
        objective: Dict[str, Any],
        constraints: List[Dict[str, Any]],
        initial_guess: Optional[List[float]] = None,
        options: Optional[Dict[str, Any]] = None,
        sets: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Initializes the schema for the optimization problem.
        :param meta: OptimalMetadata: Metadata for the optimization problem.
        :param variables: list: Variables, e.g. {"name": "x0", "lower": 0, "upper": None,
            "type": "continuous" | "integer" | "binary"}. Bounds may be None (unbounded).
        :param parameters: dict: Named numbers, lists or 2-D lists used in expressions.
        :param objective: dict: The objective, e.g. {"expr": "dot(cost, x)"}.
        :param constraints: list: e.g. {"type": "ineq", "expr": "10 - sum(x)"}; 'ineq' means
            expr >= 0 and 'eq' means expr == 0.
        :param initial_guess: list: Optional starting point (SciPy only). If omitted, the
            server starts from the middle of each variable's bounds.
        :param options: dict: Optional solver options, e.g. {"time_limit": 10} for pulp_cbc
            or {"maxiter": 1000} for scipy_slsqp.
        :param sets: dict: Optional index sets for indexed models, e.g.
            {"nurses": ["ann", "bob"], "shifts": 3}; variables may then carry
            "index": ["nurses", "shifts"] and constraints "forall": {"s": "shifts"}.
        :return: None
        """
        self.meta = meta
        self.variables = variables
        self.parameters = parameters
        self.objective = objective
        self.constraints = constraints
        self.initial_guess = initial_guess
        self.options = options
        self.sets = sets

    def to_dict(self) -> Dict[str, Any]:
        """
        Converts the schema to a dictionary format.
        :return: dict: A dictionary representation of the optimization schema.
        """
        payload: Dict[str, Any] = {
            "meta": self.meta.to_dict(),
            "variables": self.variables,
            "parameters": self.parameters,
            "objective": self.objective,
            "constraints": self.constraints,
        }
        if self.initial_guess is not None:
            payload["initial_guess"] = self.initial_guess
        if self.options:
            payload["options"] = self.options
        if self.sets:
            payload["sets"] = self.sets
        return payload


class OptimalService:
    """
    Service for interacting with the Optimal API to solve optimization problems.
    """

    def __init__(self, url: str, api_key: str, schema: OptimalSchema) -> None:
        """
        Initializes the OptimalService with the required parameters.
        :param url: The full URL of the Optimal /optimize endpoint (falls back to
            DEFAULT_OPTIMAL_URL when empty).
        :param api_key: The API key for authenticating with the Optimal service.
        :param schema: OptimalSchema: The schema representing the optimization problem.
        :return: None
        """
        self.url = url or DEFAULT_OPTIMAL_URL
        self.api_key = api_key
        self.schema = schema

    @property
    def payload(self) -> Dict[str, Any]:
        """
        Constructs the payload to be sent to the Optimal service.
        :return: dict: The payload containing the schema and metadata.
        """
        return self.schema.to_dict()

    @property
    def headers(self) -> Dict[str, str]:
        """
        Constructs the headers for the HTTP request to the Optimal service.
        :raises ValueError: If the API key is not provided.
        :return: dict: The headers including the API key for authentication.
        """
        if not self.api_key:
            raise ValueError("API key is required for OptimalService")

        return {"x-api-key": self.api_key}

    def send(self) -> Dict[str, Any]:
        """
        Sends the optimization problem to the Optimal service and returns the response.

        A 200 response is returned even when the problem is infeasible or unbounded; check
        ``result["status"]`` ("optimal", "feasible", "infeasible", "unbounded", ...) or
        ``result["success"]``.
        :raises OptimalServiceError: For any non-200 response (400 = invalid problem, with
            ``details`` listing every issue).
        :return: dict: The response from the Optimal service containing the optimization results.
        """
        import requests

        resp = requests.post(
            self.url,
            json=self.payload,
            headers=self.headers,
            timeout=30,
        )

        logger.debug(f"Status code: {resp.status_code}, Response text: {resp.text}")

        if resp.status_code != 200:
            try:
                body: Any = resp.json()
            except ValueError:
                body = resp.text
            raise OptimalServiceError(resp.status_code, body)

        result: Dict[str, Any] = resp.json()
        return result
