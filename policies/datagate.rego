package datagate

import rego.v1

default allow := false

allow if {
    input.classification == "synthetic"
    input.purpose == "product-promotion"
    input.destination == "local"
}
