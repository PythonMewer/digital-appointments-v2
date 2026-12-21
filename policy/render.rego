package dab.render
import rego.v1

deny contains "Web service must use Docker" if {
    some s in input.services
    s.type == "web"
    s.runtime != "docker"
}
deny contains "Web service must declare Frankfurt region" if {
    some s in input.services
    s.type == "web"
    s.region != "frankfurt"
}
deny contains "Web service must configure health check" if {
    some s in input.services
    s.type == "web"
    not s.healthCheckPath
}
deny contains "Database must not expose public allow-list" if {
    some d in input.databases
    object.get(d, "ipAllowList", null) != []
}
deny contains "Database must be in Frankfurt" if {
    some d in input.databases
    d.region != "frankfurt"
}
deny contains "Database must be declared" if {
    count(object.get(input, "databases", [])) == 0
}
deny contains "Web service must be declared" if {
    count([s | some s in object.get(input, "services", []); s.type == "web"]) == 0
}
deny contains "Production secret must be generated" if {
    some s in input.services
    s.type == "web"
    not some_generated_secret(s)
}
some_generated_secret(s) if {
    some e in s.envVars
    e.key == "SECRET_KEY"
    e.generateValue == true
    not e.value
}
deny contains "Web service must use the free plan" if {
    some s in input.services
    s.type == "web"
    object.get(s, "plan", "") != "free"
}

deny contains "Database must use the free plan" if {
    some d in input.databases
    object.get(d, "plan", "") != "free"
}
