# Python Script, API Version = V22
# ============================================================
# ANSYS SpaceClaim 2022 R2
# Create complete SBT substrate automatically
#
# Creates 9 independent stacked solid bodies.
# Each layer is named and colored.
# ============================================================


# ------------------------------------------------------------
# User settings
# ------------------------------------------------------------

substrate_x_mm = 31.0
substrate_y_mm = 31.0

center_at_origin = True
clear_existing_geometry = False


# Layer order: bottom -> top
# [name, thickness_um, color]

layers_bottom_to_top = [
    ["SR2",   15,   "DarkGreen"],
    ["CuL4",  18,   "Yellow"],
    ["PP2",   35,   "Magenta"],
    ["CuL3",  25,   "Yellow"],
    ["Core", 400,  "Blue"],
    ["CuL2",  25,   "Yellow"],
    ["PP1",   35,   "Magenta"],
    ["CuL1",  18,   "Yellow"],
    ["SR1",   15,   "DarkGreen"]
]


# ------------------------------------------------------------
# Create point with mm unit
# ------------------------------------------------------------

def make_point(x_mm, y_mm, z_mm):

    return Point.Create(
        MM(x_mm),
        MM(y_mm),
        MM(z_mm)
    )


# ------------------------------------------------------------
# Get newly created body
# ------------------------------------------------------------

def get_new_body(part, body_count_before):

    body_count_after = part.Bodies.Count

    if body_count_after <= body_count_before:
        return None

    return part.Bodies[body_count_after - 1]


# ------------------------------------------------------------
# Set body color
# ------------------------------------------------------------

def set_body_color(body, color_name):

    try:

        body_selection = Selection.Create(body)

        color_options = SetColorOptions()
        color_options.FaceColorTarget = FaceColorTarget.Body

        ColorHelper.SetColor(
            body_selection,
            color_options,
            Color.FromName(color_name)
        )

    except Exception as ex:

        print(
            "Color warning [{}]: {}".format(
                body.Name,
                str(ex)
            )
        )


# ------------------------------------------------------------
# Main function
# ------------------------------------------------------------

def create_substrate():

    doc = DocumentHelper.GetActiveDocument()
    part = doc.MainPart

    # Clear existing geometry if requested
    if clear_existing_geometry:

        try:

            ClearAll()

            doc = DocumentHelper.GetActiveDocument()
            part = doc.MainPart

            print("Existing geometry cleared.")

        except Exception as ex:

            print("ClearAll skipped: " + str(ex))


    # Substrate XY position
    if center_at_origin:

        x0 = -substrate_x_mm / 2.0
        x1 =  substrate_x_mm / 2.0

        y0 = -substrate_y_mm / 2.0
        y1 =  substrate_y_mm / 2.0

    else:

        x0 = 0.0
        y0 = 0.0

        x1 = substrate_x_mm
        y1 = substrate_y_mm


    z_bottom_mm = 0.0

    created_bodies = []


    print("--------------------------------------------------")
    print(
        ">>> Creating SBT: {} x {} mm".format(
            substrate_x_mm,
            substrate_y_mm
        )
    )
    print("--------------------------------------------------")


    # Create each layer
    for layer_name, thickness_um, color_name in layers_bottom_to_top:

        thickness_mm = float(thickness_um) / 1000.0
        z_top_mm = z_bottom_mm + thickness_mm

        try:

            print("Creating layer: " + layer_name)

            body_count_before = part.Bodies.Count

            print(
                "Bodies before creation: {}".format(
                    body_count_before
                )
            )


            # Create an independent body.
            # ForceIndependent prevents adjacent layers from merging.
            BlockBody.Create(
                make_point(x0, y0, z_bottom_mm),
                make_point(x1, y1, z_top_mm),
                ExtrudeType.ForceIndependent
            )


            body_count_after = part.Bodies.Count

            print(
                "Bodies after creation: {}".format(
                    body_count_after
                )
            )


            # Find the newly created body
            new_body = get_new_body(
                part,
                body_count_before
            )


            if new_body is None:

                raise Exception(
                    "No new independent body was created."
                )


            # Rename body
            new_body.Name = layer_name


            # Set body color
            set_body_color(
                new_body,
                color_name
            )


            created_bodies.append(new_body)


            print(
                "Created: {:<5} Z = {:.3f} to {:.3f} mm".format(
                    layer_name,
                    z_bottom_mm,
                    z_top_mm
                )
            )


            # Update Z position for next layer
            z_bottom_mm = z_top_mm


        except Exception as ex:

            print(
                "ERROR creating {}: {}".format(
                    layer_name,
                    str(ex)
                )
            )

            print("Script stopped at layer: " + layer_name)

            return


    print("--------------------------------------------------")
    print(
        ">>> Finished: {} solid bodies".format(
            len(created_bodies)
        )
    )

    print(
        ">>> Total thickness: {:.3f} mm".format(
            z_bottom_mm
        )
    )

    print(">>> Expected total thickness: 1.466 mm")
    print(">>> Each layer is an independent solid body.")
    print(">>> Split Body is not needed.")
    print("--------------------------------------------------")


# ------------------------------------------------------------
# Run
# ------------------------------------------------------------

create_substrate()
