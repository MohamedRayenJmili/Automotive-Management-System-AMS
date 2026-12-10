from decimal import Decimal

from app.models import Vehicle


def vehicle_summary(vehicle: Vehicle) -> str:
    parts = [vehicle.make, vehicle.model]
    generation = vehicle.generation or vehicle.model_code
    if generation:
        parts.append(generation)
    if vehicle.engine_description:
        parts.append(vehicle.engine_description)
    elif vehicle.engine_displacement_cc is not None:
        displacement_litres = Decimal(vehicle.engine_displacement_cc) / Decimal("1000")
        parts.append(f"{displacement_litres:.1f} L")
    elif vehicle.engine_code:
        parts.append(vehicle.engine_code)
    return " ".join(parts)
