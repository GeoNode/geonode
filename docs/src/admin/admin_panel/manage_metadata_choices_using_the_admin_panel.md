# Manage the base metadata choices using the admin panel

`Admin > Base` contains almost all the objects you need to populate the resource metadata choices.

![](img/metadata-base/admin-panel-metadata-contents-0001.png){ align=center }
/// caption
*Admin dashboard Base Panel*
///

In other words, it contains the options offered by the drop-down and autocomplete fields of the resource `Metadata` editor, which is opened from the `Edit Metadata` option of a resource page.

![](img/metadata-base/admin-panel-metadata-contents-0002.png){ align=center }
/// caption
*Metadata editor*
///

!!! Note
    To save the updated metadata, click the `Update` button at the top of the `Metadata` editor. The `Update` button is highlighted with a dot once some changes have been made to the metadata.

    ![](img/metadata-base/admin-panel-metadata-contents-0003.png){ align=center }
    /// caption
    *Update button*
    ///

## Hierarchical keywords

Through the `Admin > Base > Hierarchical keywords` panel, it is possible to manage all the keywords associated with resources.

![](img/metadata-base/admin-panel-metadata-contents-0004.png){ align=center }
/// caption
*Hierarchical keywords list*
///

![](img/metadata-base/admin-panel-metadata-contents-0005.png){ align=center }
/// caption
*Hierarchical keywords edit*
///

- The `Name` is the human-readable text of the keyword, which users will see.
- The `Slug` is a unique label used by the system to identify the keyword. Most of the time it is equal to the name.

Notice that through the `Position` and `Relative to` selectors, it is possible to establish a hierarchy between the available keywords. Keywords can also be reordered by dragging them in the list view.

Each user with metadata editing rights on a resource can select existing keywords or insert new ones simply by typing free text into the `Keywords` field of the `Metadata` editor.


## Licenses

Through the `Admin > Base > Licenses` panel, it is possible to manage all the licenses associated with resources.

![](img/metadata-base/admin-panel-metadata-contents-0006.png){ align=center }
/// caption
*Metadata editor Licenses*
///

!!! Warning
    It is **strongly** recommended not to publish resources without an appropriate license. Always make sure the data provider specifies the correct license and that all restrictions have been honored.

## Metadata Regions

Through the `Admin > Base > Metadata Regions` panel, it is possible to manage all the administrative areas associated with resources.

![](img/metadata-base/admin-panel-metadata-contents-0009.png){ align=center }
/// caption
*Resource Metadata Regions*
///

Notice that those regions are also used by GeoNode to filter search results through the resource list view.


## Metadata Restriction Code Types and Spatial Representation Types

Through the `Admin > Base > Metadata Restriction Code Types` and `Admin > Base > Metadata Spatial Representation Types` panels, it is possible to **update only** the metadata descriptions for restriction and spatial representation types.

Such lists are *read-only* by default because they are associated with the specific codes of the `ISO 19115` metadata schema. Changing them would require the system to provide a custom dictionary through the metadata catalog as well. This functionality is not currently supported by GeoNode.

## Metadata Topic Categories

Through the `Admin > Base > Metadata Topic Categories` panel, it is possible to manage all the resource metadata categories available in the system.

By default, GeoNode provides the standard topic categories available in the `ISO 19115` metadata schema. Changing them means the system will no longer be compliant with the standard `ISO 19115` metadata schema. `ISO 19115` metadata schema extensions are not currently supported natively by GeoNode.

GeoNode also allows you to associate [Font Awesome Icons](https://fontawesome.com/icons?d=gallery) with each topic category through their `fa-icon` code. Those icons are used by GeoNode to represent the topic category in both the `Search & Filter` menus and `Metadata` panels.

!!! Warning
    The list of `Metadata Topic Categories` on the home page is currently fixed. To change it, you need to update or override the GeoNode `index.html` HTML template.

By default, `Metadata Topic Categories` are *writable*, meaning they can be removed or created from the `Admin` panel.

It is possible to make them fixed, so only their descriptions and icons can be updated, through the [MODIFY_TOPICCATEGORY](../../setup/configuration/settings.md#modify_topiccategory) setting.
