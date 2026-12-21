package dab.render

import rego.v1

test_bad_configuration if {
    findings := deny with input as {
        "services": [
            {
                "type": "web",
                "runtime": "python",
                "region": "oregon"
            }
        ],
        "databases": []
    }
    count(findings) >= 4
}

test_good_configuration if {
    findings := deny with input as {
        "services": [
            {
                "type": "web",
                "runtime": "docker",
                "region": "frankfurt",
                "plan": "free",
                "healthCheckPath": "/health/",
                "envVars": [
                    {
                        "key": "SECRET_KEY",
                        "generateValue": true
                    }
                ]
            }
        ],
        "databases": [
            {
                "region": "frankfurt",
                "plan": "free",
                "ipAllowList": []
            }
        ]
    }
    count(findings) == 0
}

test_paid_web_service_rejected if {
    findings := deny with input as {
        "services": [
            {
                "type": "web",
                "plan": "starter"
            }
        ],
        "databases": []
    }
    "Web service must use the free plan" in findings
}

test_paid_database_rejected if {
    findings := deny with input as {
        "services": [],
        "databases": [
            {
                "plan": "basic-256mb"
            }
        ]
    }
    "Database must use the free plan" in findings
}
