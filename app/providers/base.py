import requests


class ProviderError(Exception):
    """Error controlado de conexión o respuesta de un proveedor."""
    pass


class BaseProvider:
    def __init__(self, timeout=20):
        self.timeout = timeout
        self.session = requests.Session()

    def get(self, url, params=None, headers=None):
        try:
            response = self.session.get(
                url,
                params=params,
                headers=headers,
                timeout=self.timeout
            )

            response.raise_for_status()

            try:
                data = response.json()
            except ValueError:
                raise ProviderError(
                    "El proveedor devolvió una respuesta JSON inválida."
                )

            if not isinstance(data, (dict, list)):
                raise ProviderError(
                    "El proveedor devolvió un formato de respuesta inesperado."
                )

            return data

        except requests.Timeout:
            raise ProviderError(
                "Tiempo de espera agotado al conectar con el proveedor."
            )

        except requests.HTTPError as exc:
            status = (
                exc.response.status_code
                if exc.response is not None
                else "desconocido"
            )
            raise ProviderError(
                f"Error HTTP del proveedor: {status}."
            )

        except requests.RequestException:
            raise ProviderError(
                "No se pudo establecer conexión con el proveedor."
            )
