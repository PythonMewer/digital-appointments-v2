# DAB requirements

The purpose of DAB is to allow customers to arrange a smart meter replacement without contacting Smart Field Services. Planners can also arrange meter and leakage investigations for their allocated area. This is a fictional proof of concept, not a live NWG service.

- R01: Import 500 customers, 4 planners, 4 planning areas, 16 dispatch groups and 320 appointment periods from the supplied spredsheet. Keep business identifiers as strings.
- R02: Customers sign in using their registered email and password; planners and the administrator use a separate employee login. Corporate SSO is outside the scope.
- R03: Customers can only access their own records and planners can only access their planning area. The administrator can access all areas.
- R04: Customers can only instigate appointments for SMRP. Planners and administrators can instigate SMRP, MINV or LKINV appointments. Customers can view, reschedule or cancel an existing appointment of any of the three types, subject to ownership and appointment date restrictions.
- R05: Show available periods for the next five working days, excluding today, weekends and full periods. Bank holidays are unavialable. Preserve pre-existing capacity from the workbook.
- R06: Only one active FA per customer (one service point per customer in this dataset). Generate a unique 10-digit FA_ID using the first three SP_ID digits and seven random digits.
- R07: When any authorised user reschedules an appointment, retain the original FA_ID with a status of Cancelled and create a new, unique FA_ID with the same FA_TYPE and a status of Rescheduled. Customers cannot reschedule or cancel on or after the date of the visit (UK local date). Cancelled records remain available for audit. Completed is reference data only.
- R08: A failed booking or reschedule must not change the original booking or capacity. Never exceed maximum capacity.
- R09: Import users without usable passwords. Issue a single-use activation code after a controlled identity check. Use individual passwords, not shared or derived passwords. No email to fictional addresses.
- R10: Demonstrate access control, injection protection and authentication failures through executed tests. Record actual evidence, not expected results.
- R11: Use Git, automated tests, CI, Docker, security scanning and declarative deployment. SQLite for the local assessment; PostgreSQL for concurrency in the hosted service.

## Database Design

The Entity Relationship Diagram (ERD) provides an overview of the proposed DAB database structure, including the relationships between entities and their associated primary and foreign keys.

![DAB Entity Relationship Diagram](DAB_ERD.png)

# Software Development Life Cycle (SDLC)

An iterative and incremental approach has been selected for the development of the Digital Appointment Booking (DAB) application, incorporating Agile and DevOps principles.

Although the high-level requirements and database design have been established during the planning phase, it is recognised that further requirements and technical considerations may be identified throughout development. As the project owner and developer, this approach provides me with the flexibility to review and refine the requirements as the application evolves.

The application will be developed incrementally, initially establishing the database structure and underlying authentication processes before introducing appointment creation, rescheduling and cancellation functionality. Each increment will be subject to appropriate validation and testing, with changes managed through Git and GitHub.

Testing and security will be considered throughout the SDLC, rather than being treated as separate activities towards the end of development. Automated testing, continuous integration, security scanning and containerisation will be introduced to support the quality, security and repeatability of the development and deployment processes.

The approach will also provide traceability between requirements, code changes, test results and defects identified during development. Feedback from each iteration will inform subsequent development activities, supporting continuous improvement and reducing the risk associated with deploying the finished application.

Whilst the project does not adopt a formal Scrum framework, it incorporates relevant Agile practices, including incremental delivery, adaptability and regular review. DevOps practices will extend these activities to include automated delivery, infrastructure compliance and deployment to a cloud-hosted environment.