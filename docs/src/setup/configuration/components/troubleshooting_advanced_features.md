# Troubleshooting and Advanced Features

## Common Issues and Fixes

- GeoServer/GeoNode OAuth2 does not authenticate as Administrator even using GeoNode `admin` users

    **Symptoms**

    When trying to authenticate with an `admin` user using OAuth2, the process correctly redirects to GeoServer page but I'm not a GeoServer Administrator.

    **Cause**

    That means that somehow GeoServer could not successfully complete the Authorization and Authentication process.

    The possible causes of the problem may be the following ones:

    1. The OAuth2 Authentication fails on GeoServer side

        This is usually due to an exception while trying to complete the Authentication process.

        - A typical cause is that GeoServer tries to use HTTPS connections but the GeoNode certificate is not trusted;

            In that case please refer to the section below. Also take a look at the logs, in particular the GeoServer one.
            The GeoServer logs should contain a detailed Exception explaining the cause of the problem.

        - Another possible issue is that somehow the OAuth2 handshake cannot complete successfully;

            1. Login into GeoServer as administrator through its WEB login form.

            2. Double check that all the `geonode-oauth2 - Authentication using a GeoNode OAuth2` parameters are correct. If everything is ok, take a look at the logs, in particular the GeoServer one.
               The GeoServer logs should contain a detailed Exception explaining the cause of the problem.

## How to setup `HTTPS` secured endpoints

In a production system it is a good practice to encrypt the connection between GeoServer and GeoNode. That would be possible by enabling HTTPS Protocol on the OAuth2 Endpoints.

Most of the times you will rely on a self-signed HTTPS connection using a generated certificate. That makes the connection *untrusted* and you will need to tell the GeoServer Java Virtual Machine to trust it.

This can be done by following the steps below.

For any issue take a look at the logs, in particular the GeoServer one. The GeoServer logs should contain a detailed Exception explaining the cause of the problem.
