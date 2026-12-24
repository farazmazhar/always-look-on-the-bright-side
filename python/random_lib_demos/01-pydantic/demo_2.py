from pydantic import BaseModel, Field, ValidationError


class AddParams(BaseModel):
    a: float = Field(..., description="First number to add")
    b: float = Field(..., description="Second number to add")


def add(params: AddParams) -> float:
    return params.a + params.b


if __name__ == "__main__":
    # Example usage
    try:
        params = AddParams(a=5)
        result = add(params)
        print(f"Result of addition: {result}")
    except ValidationError as e:
        raise e
